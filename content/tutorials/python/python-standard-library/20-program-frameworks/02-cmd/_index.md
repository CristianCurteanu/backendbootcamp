---
title: 'Support for line-oriented command interpreters'
description: 'Build interactive command-line shells with cmd. Write do_ commands, get help and tab completion, and run scripted sessions for tests.'
linkTitle: 'Support for line-oriented command interpreters'
weight: 2
---

{{< part "concept" "Why cmd" >}}

Some tools are better as a **shell**: you start them once, then type many commands (`add`, `list`, `quit`). Database clients, admin consoles and debuggers work like this. The **cmd** module gives you the loop, the help system and the command parsing. You only write one method per command.

{{< part "code" "A small to-do shell" >}}

```python {output=auto}
import cmd
import io

class TodoShell(cmd.Cmd):
    prompt = "todo> "
    intro = "Type help or ? to list commands."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.items: list[str] = []

    def do_add(self, arg: str) -> None:
        """add TEXT -- add an item"""
        self.items.append(arg)
        print(f"added: {arg}")

    def do_list(self, arg: str) -> None:
        """list -- show all items"""
        for number, item in enumerate(self.items, 1):
            print(f"{number}. {item}")

    def do_quit(self, arg: str) -> bool:
        """quit -- leave the shell"""
        return True

    def emptyline(self) -> bool:
        return False

script = io.StringIO("add buy milk\nadd write lesson\nlist\nhelp add\nquit\n")
shell = TodoShell(stdin=script, stdout=None)
shell.use_rawinput = False
shell.prompt = ""              # hide the prompt in this scripted run
shell.cmdloop(intro="")
```

```text {filename="Output"}
added: buy milk
added: write lesson
1. buy milk
2. write lesson
add TEXT -- add an item
```

- A method named `do_NAME` handles the command `NAME`. `arg` is the rest of the line.
- The **docstring** becomes the help text for `help NAME`.
- Return `True` from a command to stop the loop.
- `use_rawinput = False` with `stdin=` lets you feed a script. This is how you **test** a shell.

{{< part "ops" "Pitfalls and checks" >}}

- `arg` is **one string**. Split it yourself with `shlex.split(arg)` to support quotes.
- By default, an empty line **repeats the last command**. Override `emptyline` to change it.
- Handle errors inside commands. An unhandled exception ends the whole shell.
- Unknown commands call `default(line)`. Override it for a friendly message.
- Tab completion works on Linux and macOS when `readline` is available. Add `complete_NAME` methods for argument completion.
- For larger tools with subcommands and options, `argparse` or libraries like Click and Typer are better.

```python {output=auto}
import cmd
import io

shell = cmd.Cmd(stdin=io.StringIO(""), stdout=io.StringIO())
shell.onecmd("unknown")
print(repr(shell.stdout.getvalue()))
```

```text {filename="Output"}
'*** Unknown syntax: unknown\n'
```

{{< part "impact" "What you can do now" >}}

- Build an interactive shell with a few methods.
- Test it with a scripted input.
- Know when to use `argparse` or Click instead.

{{< quiz id="cmd1" q="Which method name handles the command 'list'?" options="do_list|cmd_list|list_do" answer="1" explain="Methods named `do_NAME` handle the command NAME." >}}
