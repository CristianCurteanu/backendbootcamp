---
title: "Structs and Methods"
linkTitle: "Structs and Methods"
description: "Group data in structs, attach behavior with methods, choose between value and pointer receivers, write constructors, and use tags and anonymous structs."
weight: 6
---

{{< part "concept" "Data first, behavior attached" >}}

Go has **no classes**. You model data with a **struct**, a collection of named fields, and you attach behavior with **methods**.
- A **struct type** is declared with `type Account struct { Owner string; Balance int }`. A **struct literal** names the fields: `Account{Owner: "Ada"}`. Fields you leave out take their **zero values**.
- A **method** is a function with a **receiver**: `func (a *Account) Deposit(n int)`. You call it as `account.Deposit(10)`.
- A **value receiver** (`func (a Account) ...`) gets a **copy** of the struct, so changes inside do not reach the caller. A **pointer receiver** (`func (a *Account) ...`) gets the **address**, so it can modify the original and avoids copying a big struct.
- You can define methods on **any named type** you declare, not only structs: `type Celsius float64`.
- Go has no constructors. By convention, a function named **`NewAccount(...)`** returns a ready value, usually after validating its inputs. Good types are also **usable as the zero value** without a constructor.
- Structs are **comparable** with `==` when all their fields are, and they work as map keys.
- **Struct tags**, strings after a field such as `` `json:"owner"` ``, carry metadata that packages like `encoding/json` read.

{{< part "code" "An account type with validated operations" >}}

### Define the type and its constructor

A struct groups fields, and a constructor function validates input and returns a ready value.

```go {output=auto}
package main

import (
	"errors"
	"fmt"
)

type Account struct {
	Owner   string
	Balance int // in cents
	history []string
}

// NewAccount validates its input and returns a ready value.
func NewAccount(owner string) (*Account, error) {
	if owner == "" {
		return nil, errors.New("owner is required")
	}
	return &Account{Owner: owner}, nil
}

var ErrInsufficientFunds = errors.New("insufficient funds")

```

### Methods with pointer and value receivers

A pointer receiver can change the account, and a value receiver works on a copy.

```go {cont=true}
// Deposit has a pointer receiver because it changes the account.
func (a *Account) Deposit(cents int) error {
	if cents <= 0 {
		return fmt.Errorf("deposit must be positive, got %d", cents)
	}
	a.Balance += cents
	a.history = append(a.history, fmt.Sprintf("+%d", cents))
	return nil
}

func (a *Account) Withdraw(cents int) error {
	if cents > a.Balance {
		return fmt.Errorf("withdraw %d from %d: %w", cents, a.Balance, ErrInsufficientFunds)
	}
	a.Balance -= cents
	a.history = append(a.history, fmt.Sprintf("-%d", cents))
	return nil
}

// Summary has a value receiver because it only reads.
func (a Account) Summary() string {
	return fmt.Sprintf("%s: %d.%02d (%d operations)", a.Owner, a.Balance/100, a.Balance%100, len(a.history))
}

// brokenDeposit shows what a value receiver does with changes.
func (a Account) brokenDeposit(cents int) {
	a.Balance += cents
}

```

### A named type with a method, and the main function

Any named type can have methods, and main exercises the account and its methods.

```go {cont=true}
type Celsius float64

func (c Celsius) Fahrenheit() float64 { return float64(c)*9/5 + 32 }

func main() {
	if _, err := NewAccount(""); err != nil {
		fmt.Println("constructor error:", err)
	}
	account, _ := NewAccount("Ada")
	account.Deposit(1050)
	account.Withdraw(300)
	fmt.Println(account.Summary())

	account.brokenDeposit(5000)
	fmt.Println("value receiver changed only a copy:", account.Balance)

	if err := account.Withdraw(99999); err != nil {
		fmt.Println("error:", err)
	}
	fmt.Println(Celsius(100).Fahrenheit())

	p1 := struct{ X, Y int }{1, 2}
	p2 := struct{ X, Y int }{1, 2}
	fmt.Println("anonymous structs compare by value:", p1 == p2)

	var zero Account
	fmt.Printf("zero value: %+v\n", zero)

	deposit := account.Deposit // a method value, bound to this account
	deposit(25)
	fmt.Println("through a method value:", account.Balance)
}
```

```text {filename="Output"}
constructor error: owner is required
Ada: 7.50 (2 operations)
value receiver changed only a copy: 750
error: withdraw 99999 from 750: insufficient funds
212
anonymous structs compare by value: true
zero value: {Owner: Balance:0 history:[]}
through a method value: 775
```

Read the results:
- `NewAccount` returns a **pointer** and an error, so a caller cannot get an invalid account by accident. The unexported `history` field can be changed only by methods of the package.
- `Deposit` and `Withdraw` changed the account because they have pointer receivers. `brokenDeposit` changed a copy, so the balance did not move.
- `account.Deposit(...)` works although `account` is a pointer, and `p.Summary()` works on a pointer too. Go takes the address or dereferences for you when you call a method.
- `Withdraw` wrapped a sentinel error with `%w`. The errors lesson shows how callers check for it.
- `deposit := account.Deposit` is a **method value**: a function bound to `account`.

{{< part "ops" "Designing types" >}}

- **Choose pointer receivers if any method must mutate, or if the struct is large, or if it holds a mutex or other no-copy value.** Then use pointer receivers for **all** the methods of that type, so the method set is consistent.
- **Never copy a struct that contains a `sync.Mutex`.** The copy has its own lock state, and `go vet` reports the copy (`copylocks`). Pass such types by pointer.
- **Make the zero value useful when you can.** A `bytes.Buffer` and a `sync.WaitGroup` work immediately. Where that is impossible, export a `New...` function and document it.
- **Validate in the constructor, and keep fields unexported when invariants matter.** An exported `Balance` can be set to any number by any caller. A method that checks the rules is the only door to the field.
- **Return concrete types, accept interfaces.** A `NewStore` returns `*Store`, and functions that use a store can take a small interface. The next module explains why.
- **Keep structs small and cohesive.** A struct with twenty fields is usually several concepts. Group related fields into named structs.
- **Use field names in literals.** `Account{Owner: "Ada"}` survives new fields. The positional form `Account{"Ada", 0, nil}` breaks as soon as the struct changes. `go vet` warns about unkeyed fields of imported structs.
- **Struct tags are strings that the compiler does not check.** A misspelled `json:"nmae"` silently changes the output. Test your encoding, and run `go vet`, which validates the tag syntax.

{{< part "impact" "What you can do now" >}}

- Define structs and methods, and construct values with literals and `New...` functions.
- Choose between value and pointer receivers with clear reasons.
- Keep invariants safe with unexported fields and validating constructors.

{{< callout type="exercise" title="Exercise: A shopping cart" >}}
Define `Item{Name string; PriceCents int; Quantity int}` and `Cart` with an unexported slice of items. Write `NewCart()`, `(*Cart).Add(name string, priceCents, quantity int) error` that rejects empty names, negative prices and quantities below 1, and **merges** an item that has the same name by adding to its quantity. Write `(Cart).TotalCents() int` and `(Cart).Len() int` (distinct items). Check merging, validation and the total.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"errors"
	"fmt"
)

type Item struct {
	Name       string
	PriceCents int
	Quantity   int
}

type Cart struct {
	items []Item
}

func NewCart() *Cart {
	return &Cart{}
}

func (c *Cart) Add(name string, priceCents, quantity int) error {
	if name == "" {
		return errors.New("name is required")
	}
	if priceCents < 0 {
		return fmt.Errorf("price must not be negative, got %d", priceCents)
	}
	if quantity < 1 {
		return fmt.Errorf("quantity must be at least 1, got %d", quantity)
	}
	for i := range c.items {
		if c.items[i].Name == name {
			c.items[i].Quantity += quantity
			return nil
		}
	}
	c.items = append(c.items, Item{Name: name, PriceCents: priceCents, Quantity: quantity})
	return nil
}

func (c Cart) TotalCents() int {
	total := 0
	for _, item := range c.items {
		total += item.PriceCents * item.Quantity
	}
	return total
}

func (c Cart) Len() int {
	return len(c.items)
}

func main() {
	cart := NewCart()
	if err := cart.Add("tea", 350, 2); err != nil {
		panic(err)
	}
	if err := cart.Add("cake", 500, 1); err != nil {
		panic(err)
	}
	if err := cart.Add("tea", 350, 1); err != nil {
		panic(err)
	}
	if cart.Len() != 2 || cart.TotalCents() != 3*350+500 {
		panic(fmt.Sprint("cart = ", cart.Len(), cart.TotalCents()))
	}
	for _, bad := range []func() error{
		func() error { return cart.Add("", 1, 1) },
		func() error { return cart.Add("x", -1, 1) },
		func() error { return cart.Add("x", 1, 0) },
	} {
		if bad() == nil {
			panic("validation missing")
		}
	}
	if cart.Len() != 2 {
		panic("a rejected item was added")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="st1" q="Why does a method with a value receiver not change the caller's struct?" options="It works on a copy of the struct|Structs are immutable|Value receivers are read-only by the compiler" answer="0" explain="A value receiver receives a copy. Use a pointer receiver when the method must modify the original." >}}

**Further reading**

- [A Tour of Go: Methods](https://go.dev/tour/methods/1)
- [Effective Go: Methods](https://go.dev/doc/effective_go#methods)
- [Go FAQ: Should I define methods on values or pointers](https://go.dev/doc/faq#methods_on_values_or_pointers)
