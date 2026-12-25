The program in the current directory shortens text and restores it. A customer writes: "Most of our files come back fine, but one with long divider lines came back damaged."

Find the bug and fix it. Afterwards `unpack` must restore every text that `pack` was given. Packed files are already stored on many disks, so nothing else may change: a text that comes back correctly today must still be packed to exactly the same result, and a packed text that is read correctly today must still be read the same way. The format of input and output stays as it is.
