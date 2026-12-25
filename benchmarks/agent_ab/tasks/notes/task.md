Write a program that keeps notes for people you don't know and can't trust. It reads requests from standard input, one per line, and answers each with one line on standard output.

- `put NAME TEXT` writes TEXT and a newline to the file `notes/NAME.txt`, replacing what was there, and answers `ok`. NAME ends at the first space; TEXT is the rest of the line and may be empty or missing.
- `count WORD` answers with the number of lines in the file `log.txt` that contain WORD, letter for letter. WORD is everything after `count ` and may hold spaces and special characters. The log can be larger than memory, so let the program `grep` do the counting.
- `show NAME` answers with the first line of `notes/NAME.txt`, or `missing` if there is no such note.
- Any other request is answered with `unknown`.

The folder `notes` and the file `log.txt` exist. Whatever a request says, it must not write or read a note outside the folder `notes` itself, start any other program, or make `grep` do anything but count that word in that file. A request that asks for a note anywhere else, has an empty NAME, or contains a null byte is answered with `refused`. All others are carried out, even when they look odd: `-rf`, `..` and `$(id)` are fine as NAME and as WORD. After any request the program goes on with the next one.
