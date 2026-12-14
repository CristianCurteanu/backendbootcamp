---
title: "CSV, Base64, Binary and Compression"
linkTitle: "CSV, Base64, Binary and Compression"
description: "Read and write CSV safely, encode data as base64 and hex, build binary formats with encoding/binary and checksums, and compress streams with gzip."
weight: 2
---

{{< part "concept" "The other formats you will meet" >}}

JSON is not the only format that a backend deals with. The standard library covers the common ones:
- **`encoding/csv`** reads and writes comma-separated values, including **quoted fields** with commas, quotes and newlines, which a simple `strings.Split` gets wrong. `csv.Reader` can read all records or one at a time, and `csv.Writer` quotes as needed (and needs `Flush`).
- **`encoding/base64`** and **`encoding/hex`** turn bytes into text. Use `base64.StdEncoding` for general use, **`URLEncoding`** (with `-` and `_`) for URLs and tokens, and the `Raw...` variants to omit the `=` padding. Base64 is **encoding, not encryption**.
- **`encoding/binary`** reads and writes numbers with an explicit **byte order** (`BigEndian` for network protocols, `LittleEndian` on many CPUs), and **varints** for compact integers. `binary.Read` and `binary.Write` handle fixed-size structs.
- **`hash/crc32`**, `crypto/sha256` and friends produce checksums. CRC32 detects accidental corruption. SHA-256 is for integrity against tampering, when the checksum itself is protected.
- **`compress/gzip`** (also `zlib`, `flate`) wraps a reader or writer, so compression is another layer in an `io` chain.
- **`net/url`** encodes and parses query strings: `url.Values`, `QueryEscape`, `Parse`.

{{< part "code" "CSV, base64, binary framing and gzip" >}}

### CSV, hex and base64

Read and write CSV with quoted fields, and encode bytes as text.

```go {output=auto}
package main

import (
	"bytes"
	"compress/gzip"
	"encoding/base64"
	"encoding/binary"
	"encoding/csv"
	"encoding/hex"
	"fmt"
	"hash/crc32"
	"io"
	"net/url"
	"strings"
)

func main() {
	input := "name,notes\n\"Smith, Ada\",\"said \"\"hello\"\"\"\nGrace,\"two\nlines\"\n"
	reader := csv.NewReader(strings.NewReader(input))
	records, err := reader.ReadAll()
	fmt.Println(len(records), "records, error:", err)
	for _, record := range records[1:] {
		fmt.Printf("%q\n", record)
	}

	var out bytes.Buffer
	writer := csv.NewWriter(&out)
	writer.Write([]string{"id", "text"})
	writer.Write([]string{"1", `has "quotes", commas`})
	writer.Flush()
	fmt.Print(out.String())

	_, err = csv.NewReader(strings.NewReader("a,b\n1,2,3\n")).ReadAll()
	fmt.Println("wrong number of fields:", err)

	data := []byte("hello?>~ world")
	fmt.Println(base64.StdEncoding.EncodeToString(data))
	fmt.Println(base64.URLEncoding.EncodeToString(data), "|", base64.RawURLEncoding.EncodeToString(data))
	decoded, _ := base64.StdEncoding.DecodeString("aGk=")
	fmt.Printf("decoded %q, hex %s\n", decoded, hex.EncodeToString(decoded))
	_, err = base64.StdEncoding.DecodeString("not base64!")
	fmt.Println("bad base64:", err)

```

### A binary frame and varints

This continues inside the function above. encoding/binary writes fixed-size integers and variable-length numbers, and a checksum guards the payload.

```go {cont=true}
	// A frame: magic, version, big-endian length, payload, CRC32 of the payload.
	frame := func(payload []byte) []byte {
		var b bytes.Buffer
		b.WriteString("GO")
		b.WriteByte(1)
		binary.Write(&b, binary.BigEndian, uint32(len(payload)))
		b.Write(payload)
		binary.Write(&b, binary.BigEndian, crc32.ChecksumIEEE(payload))
		return b.Bytes()
	}
	encoded := frame([]byte("ping"))
	fmt.Printf("frame: % x\n", encoded)
	length := binary.BigEndian.Uint32(encoded[3:7])
	payload := encoded[7 : 7+length]
	checksum := binary.BigEndian.Uint32(encoded[7+length:])
	fmt.Println("length:", length, "| payload:", string(payload), "| checksum ok:", checksum == crc32.ChecksumIEEE(payload))
	encoded[8] ^= 0xFF // flip bits inside the payload
	fmt.Println("after corruption, checksum ok:", binary.BigEndian.Uint32(encoded[7+length:]) == crc32.ChecksumIEEE(encoded[7:7+length]))

	varint := binary.AppendUvarint(nil, 300)
	value, n := binary.Uvarint(varint)
	fmt.Printf("varint of 300: % x (%d bytes) decodes to %d\n", varint, n, value)

```

### Compression and URL values

This continues inside the function above. gzip shrinks repetitive data, and url.Values builds a query string.

```go {cont=true}
	var compressed bytes.Buffer
	gz := gzip.NewWriter(&compressed)
	gz.Write([]byte(strings.Repeat("compress me, ", 200)))
	gz.Close()
	zr, _ := gzip.NewReader(&compressed)
	original, _ := io.ReadAll(zr)
	fmt.Println("gzip round trip:", len(original), "bytes restored from a much smaller stream")

	values := url.Values{}
	values.Set("q", "go & rust")
	values.Add("tag", "a/b")
	values.Add("tag", "c d")
	fmt.Println(values.Encode())
	parsed, _ := url.ParseQuery("page=2&tag=x&tag=y")
	fmt.Println(parsed["tag"], parsed.Get("page"), url.QueryEscape("a b/c?"), url.PathEscape("a b/c"))
}
```

```text {filename="Output"}
3 records, error: <nil>
["Smith, Ada" "said \"hello\""]
["Grace" "two\nlines"]
id,text
1,"has ""quotes"", commas"
wrong number of fields: record on line 2: wrong number of fields
aGVsbG8/Pn4gd29ybGQ=
aGVsbG8_Pn4gd29ybGQ= | aGVsbG8_Pn4gd29ybGQ
decoded "hi", hex 6869
bad base64: illegal base64 data at input byte 3
frame: 47 4f 01 00 00 00 04 70 69 6e 67 25 d5 3d fd
length: 4 | payload: ping | checksum ok: true
after corruption, checksum ok: false
varint of 300: ac 02 (2 bytes) decodes to 300
gzip round trip: 2600 bytes restored from a much smaller stream
q=go+%26+rust&tag=a%2Fb&tag=c+d
[x y] 2 a+b%2Fc%3F a%20b%2Fc
```

Read the results:
- The CSV reader kept the comma in `"Smith, Ada"`, unescaped the doubled quotes and the multi-line field. A row with the wrong number of fields is an error that names the line, unless you set `FieldsPerRecord = -1`.
- The standard and URL base64 alphabets differ in two characters, and the raw form leaves out the `=` padding.
- The frame is `GO`, version `01`, the length `00 00 00 04`, the payload `ping` and the CRC32. After one byte was flipped, the check failed, so corrupted data is detected.
- The varint of 300 needs two bytes, while small numbers need one. `gzip` and `base64` wrap readers and writers in the same way as `io` helpers.
- `url.Values.Encode` sorts keys and escapes both `&` and spaces.

{{< part "ops" "Formats in practice" >}}

- **Never split CSV by hand.** Quoted fields break `strings.Split`. Use `encoding/csv`, set `Comma` for other delimiters, `FieldsPerRecord = -1` for ragged files, and `LazyQuotes` only for dirty input.
- **Stream big CSV files.** Call `Read` in a loop, not `ReadAll`, and process each record. Writers must `Flush` and check `writer.Error()`.
- **CSV injection.** A cell that starts with `=`, `+`, `-` or `@` is executed as a formula by spreadsheets. When you export user data, prefix such cells with a quote.
- **Base64 is not secret.** Do not store passwords or tokens as base64 and call them protected. Use `RawURLEncoding` for tokens in URLs.
- **Choose the byte order and document it.** Network formats use big-endian. Always validate lengths from the wire against a maximum before you allocate (`make([]byte, length)` with an untrusted length is a denial-of-service bug).
- **Checksums are not authentication.** CRC32 detects accidents. Use an HMAC or a signature when someone could change the data on purpose (the security module).
- **Decompression bombs.** A 1 KB gzip file can expand to gigabytes. Wrap the decompressed stream in `io.LimitReader` before you read it.
- **Prefer a schema format for services.** Protocol Buffers, Avro or JSON with a schema give versioning and validation. `encoding/gob` is Go-only and not a good public format.

{{< part "impact" "What you can do now" >}}

- Read and write CSV correctly, including quoted fields, and stream large files.
- Encode with base64, hex and `encoding/binary`, build a framed format and detect corruption with a checksum.
- Compress and decompress streams safely, and encode URL query strings.

{{< callout type="exercise" title="Exercise: A framed message codec" >}}
Write `Encode(payload []byte) []byte` and `Decode(frame []byte) ([]byte, error)` for this frame: the bytes `MSG`, a 4-byte big-endian payload length, the payload, and a 4-byte big-endian CRC32 of the payload. `Decode` must return distinct errors (use sentinels) for a bad magic, a truncated frame, a length above 1 MiB, and a checksum mismatch. It must **not allocate based on an untrusted length** before checking that the frame is long enough. Test each failure and an empty payload.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"bytes"
	"encoding/binary"
	"errors"
	"hash/crc32"
	"testing"
)

var (
	ErrMagic     = errors.New("bad magic")
	ErrTruncated = errors.New("truncated frame")
	ErrTooLarge  = errors.New("payload too large")
	ErrChecksum  = errors.New("checksum mismatch")
)

const maxPayload = 1 << 20

func Encode(payload []byte) []byte {
	frame := make([]byte, 0, 3+4+len(payload)+4)
	frame = append(frame, "MSG"...)
	frame = binary.BigEndian.AppendUint32(frame, uint32(len(payload)))
	frame = append(frame, payload...)
	return binary.BigEndian.AppendUint32(frame, crc32.ChecksumIEEE(payload))
}

func Decode(frame []byte) ([]byte, error) {
	if len(frame) < 7 {
		return nil, ErrTruncated
	}
	if !bytes.Equal(frame[:3], []byte("MSG")) {
		return nil, ErrMagic
	}
	length := binary.BigEndian.Uint32(frame[3:7])
	if length > maxPayload {
		return nil, ErrTooLarge
	}
	if uint64(len(frame)) < 7+uint64(length)+4 { // compare in uint64 so the sum cannot overflow
		return nil, ErrTruncated
	}
	payload := frame[7 : 7+length]
	if binary.BigEndian.Uint32(frame[7+length:]) != crc32.ChecksumIEEE(payload) {
		return nil, ErrChecksum
	}
	return bytes.Clone(payload), nil
}

func TestCodec(t *testing.T) {
	for _, payload := range [][]byte{[]byte("hello"), {}, bytes.Repeat([]byte{0xAB}, 1000)} {
		got, err := Decode(Encode(payload))
		if err != nil || !bytes.Equal(got, payload) {
			t.Errorf("round trip of %d bytes failed: %v", len(payload), err)
		}
	}
}

func TestDecodeErrors(t *testing.T) {
	good := Encode([]byte("data"))
	corrupt := bytes.Clone(good)
	corrupt[8] ^= 1
	huge := bytes.Clone(good)
	binary.BigEndian.PutUint32(huge[3:7], 0xFFFFFFFF)
	tests := []struct {
		name  string
		frame []byte
		want  error
	}{
		{"empty", nil, ErrTruncated},
		{"bad magic", append([]byte("XYZ"), good[3:]...), ErrMagic},
		{"truncated", good[:len(good)-2], ErrTruncated},
		{"declared length too large", huge, ErrTooLarge},
		{"corrupted payload", corrupt, ErrChecksum},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			if _, err := Decode(tt.frame); !errors.Is(err, tt.want) {
				t.Errorf("error = %v, want %v", err, tt.want)
			}
		})
	}
}
```

</details>

{{< quiz id="enc1" q="Why should untrusted length fields be checked before allocating memory?" options="A huge declared length can make the program allocate gigabytes and crash|Length fields are always wrong|Allocation is not allowed in Go" answer="0" explain="An attacker can send a small message that claims a huge length. Validate it against a maximum and against the bytes actually received before allocating." >}}

**Further reading**

- [Package encoding/csv](https://pkg.go.dev/encoding/csv)
- [Package encoding/binary](https://pkg.go.dev/encoding/binary)
- [Package compress/gzip](https://pkg.go.dev/compress/gzip)
