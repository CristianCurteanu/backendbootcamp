---
title: "Shell Basics and Pipelines"
linkTitle: "Shell Basics and Pipelines"
description: "Learn how the shell starts programs and connects them with pipes, how to redirect output, read exit codes, quote safely and build small data pipelines."
weight: 1
---

{{< part "concept" "Why every backend engineer uses a shell" >}}

The **shell** is a program that reads a command, starts it as a new process (with `fork` and `exec`, as you saw before), waits for it, and shows the result. The most common shell is **bash**.

Its main idea is **small tools that you combine**. Each tool does one job, reads from **standard input** and writes to **standard output**. The shell connects them:

- A **pipe** (`a | b`) sends the output of `a` into the input of `b`.
- A **redirect** (`> file`, `>> file`, `2> file`) sends output to a file.
- An **exit code** (`$?`) tells if the last command worked: `0` is success.

With only a few tools you can search, count, sort and summarize text, which is most of what you do with logs and files.

A pipe connects the output of one program to the input of the next.

```mermaid
flowchart LR
  A["cat log"] -->|"stdout to stdin"| B["grep ERROR"] -->|"stdout to stdin"| C["sort | uniq -c"] --> D["terminal"]
```

{{< part "code" "Commands, pipes, redirects and exit codes" >}}

```bash {output=auto}
printf 'the cat\nthe dog\nthe cat sat\n' > words.txt           # create a file with a redirect

cat words.txt | wc -l                                           # count lines
grep -c cat words.txt                                           # lines that contain "cat"

# the classic: the most frequent words
tr -s ' ' '\n' < words.txt | sort | uniq -c | sort -rn | head -n 3

echo "--- exit codes and && / ||"
grep -q dog words.txt && echo "found dog"
grep -q bird words.txt || echo "no bird (exit code was $?)"

echo "--- variables and quoting"
name="my file.txt"
touch "$name"
ls -1 | grep -c "my file"
```

```text {filename="Output"}
3
2
      3 the
      2 cat
      1 sat
--- exit codes and && / ||
found dog
no bird (exit code was 1)
--- variables and quoting
1
```

Read the pipeline from left to right: `tr` puts one word per line, `sort` groups equal words, `uniq -c` counts them, `sort -rn` puts the largest count first, `head` keeps three.

The shell does this with plain system calls. You can do the same from Python:

```python {output=auto}
import subprocess

words = subprocess.Popen(["printf", "the cat\nthe dog\nthe cat sat\n"], stdout=subprocess.PIPE)
split = subprocess.Popen(["tr", "-s", " ", "\n"], stdin=words.stdout, stdout=subprocess.PIPE)
words.stdout.close()
counts = subprocess.run(["sort"], stdin=split.stdout, capture_output=True, text=True)
split.stdout.close()
print(counts.stdout.split())          # the same as: printf ... | tr -s " " "\n" | sort
```

```text {filename="Output"}
['cat', 'cat', 'dog', 'sat', 'the', 'the', 'the']
```

{{< part "ops" "Where shell scripts go wrong" >}}

- **Always quote variables:** `"$file"`, not `$file`. Unquoted values split at spaces and expand wildcards.
- **A pipeline's exit code is the last command's.** `false | true` succeeds. Use `set -o pipefail` to fail if **any** step fails.
- **Stop on the first error** in scripts: `set -euo pipefail` (exit on error, on unset variables, and on pipe failures).
- **Dangerous deletions:** `rm -rf "$DIR/"` with an empty `$DIR` becomes `rm -rf /`. Use `"${DIR:?must be set}"`.

```bash {output=auto}
false | true; echo "without pipefail: $?"
set -o pipefail
false | true; echo "with pipefail:    $?"

set +o pipefail
unset DIR
( echo "${DIR:?DIR must be set}" ) 2>&1 | sed 's/^.*DIR:/DIR:/'
```

```text {filename="Output"}
without pipefail: 0
with pipefail:    1
DIR: DIR must be set
```

| Symptom | Likely cause | First action |
|---|---|---|
| A script keeps running after an error | No `set -e` | Add `set -euo pipefail` at the top |
| "No such file" for names with spaces | Unquoted variable | Quote it: `"$name"` |
| A pipeline seems to succeed but data is missing | Early step failed, exit code hidden | Use `pipefail`, check `${PIPESTATUS[@]}` |

Run `shellcheck script.sh` to find these mistakes automatically.

{{< part "impact" "What you can do now" >}}

- Combine commands with pipes and redirects to analyze text.
- Read exit codes, and use `&&`, `||` and `set -euo pipefail`.
- Quote variables, and avoid the empty-variable deletion trap.

{{< callout type="exercise" title="Exercise: Find the three most common words" >}}
In bash, build a pipeline that reads `text.txt` and prints the **three most frequent words in lowercase**, one per line with their counts, most frequent first. Ignore punctuation `.,!?`. The text is created for you.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```bash {check=true}
printf 'The cat. The dog! the cat sat, the cat dog.\n' > text.txt
result="$(tr 'A-Z' 'a-z' < text.txt | tr -d '.,!?' | tr -s ' ' '\n' | grep -v '^$' | sort | uniq -c | sort -rn | head -n 3 | awk '{print $2":"$1}' | tr '\n' ' ')"
test "$result" = "the:4 cat:3 dog:2 " || { echo "got: $result"; exit 1; }
```

</details>

{{< quiz id="sh1" q="What does set -o pipefail change?" options="A pipeline fails if any command in it fails|It makes pipes faster|It turns off pipes" answer="1" explain="Without it, only the last command decides the exit code of a pipeline." >}}

**Further reading**

- [GNU Bash Reference Manual](https://www.gnu.org/software/bash/manual/bash.html)
- [Linux man-pages: bash](https://man7.org/linux/man-pages/man1/bash.1.html)
- [ShellCheck, a static analysis tool for shell scripts](https://www.shellcheck.net/)
