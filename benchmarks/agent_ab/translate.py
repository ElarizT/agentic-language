"""Recorded programs and patches, in today's language.

`byte(s, i)` has become `code(s, i)`, because positions in text now count characters. The recordings stay as
they are; to submit one again, this renames the function and brings the hashes in the patch up to date."""
import glob, os, re, subprocess


def renamed(text):
    return re.sub(r"\bbyte\(", "code(", text)


def hashes(ratchet, folder):
    """{(file, function): hash}"""
    res = {}
    for f in glob.glob(f"{folder}/*.rat"):
        out = subprocess.run([ratchet, "ls", os.path.basename(f)], cwd=folder, capture_output=True, text=True).stdout
        for h, name in re.findall(r"^([0-9a-f]{10}) fn (\w+)", out, re.M):
            res[os.path.basename(f), name] = h
    return res


def today(ratchet, folder, patch):
    """Translate the program in `folder` in place. Returns the translated patch."""
    before = hashes(ratchet, folder)
    for f in glob.glob(f"{folder}/*.rat"):
        text = open(f).read()
        if renamed(text) != text:
            open(f, "w").write(renamed(text))
    after = hashes(ratchet, folder)
    patch = renamed(patch)
    for (f, name), h in before.items():
        if after[f, name] != h:
            patch = re.sub(rf"\b{name}(\s+){h}\b", rf"{name}\g<1>{after[f, name]}", patch)
    return patch
