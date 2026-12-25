# Security policy

VaarthAI listens to the keyboard, opens the microphone, reads the screen behind its pill, types into other programs and, in prompt mode, may hold an API key. Problems in any of those matter, so thank you for looking.

## Supported versions

Only the latest code on the `main` branch is supported. There are no older release lines yet; fixes land on `main`.

## How to report

Please **don't open a public issue** for a security problem.

1. **First choice:** GitHub private vulnerability reporting. On the repository page, open **Security**, then **Report a vulnerability**. Only the maintainer sees it.
2. **If you can't use GitHub:** email the maintainer, using the address on the [project website](https://hoppdie.github.io/vaarthAI/#contact), with "VaarthAI security" in the subject.

Helpful to include: what you found, the steps to reproduce it, the commit or version (`VaarthAI 0.2.0` in **Help, Report a problem, Copy details**), your Windows version, and what an attacker would gain. Please don't send real recordings, passwords or keys; made-up ones are enough.

## In scope

- Anything that could make **audio or text leave the PC** when the user didn't choose it: audio sent anywhere at all, text sent outside prompt mode or to a service other than the one the user picked, or recordings saved without consent.
- **Typing into the wrong place**: text going into a window the user wasn't in when they finished speaking, into a password box VaarthAI should have recognised, or with control characters that act as key presses.
- **Prompt mode keys** kept in Windows Credential Manager: a key ending up in a file, a log, a crash report, the clipboard or a report link, or being readable by something it shouldn't be.
- **Setup and its downloads**: anything that lets Setup install a file other than the one it checked (PyTorch wheel hashes, packages pinned in `sidecar/constraints.txt`, the models from Hugging Face), or that needs administrator rights or weakens a Windows protection.
- The keyboard handling (Raw Input): anything that stores, sends or changes the user's key presses.
- The error log and report links containing what the user said.

## Out of scope

- Problems that need an attacker who already runs code as the same Windows user. They can read the same files and keys VaarthAI can.
- Bugs in PyTorch, Whisper, Qt or other dependencies with no VaarthAI-specific angle: please report those upstream (and tell us if we should update a pin).
- What an online prompt-mode service does with text the user chose to send it.
- Smart App Control blocking VaarthAI. That's a known limit, not a vulnerability, and the fix is never to switch it off.

## What to expect

VaarthAI is maintained by one person in their spare time, so please be patient:

- An acknowledgement, usually within a week.
- A first assessment and a plan once the problem is understood and reproduced.
- A fix on `main` as soon as it reasonably can be done, with credit to you in the commit and the changelog unless you'd rather stay anonymous.

Please give a reasonable time for a fix before telling anyone else. If the problem is serious and you hear nothing for two weeks, a reminder email is welcome.
