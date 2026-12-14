"""Career OS claim-reference validator. Specification: docs/validator-specification.md.

A pass means the format was followed and references resolve to eligible,
unchanged approved records. It does not show that any statement is true.
"""

import argparse
import contextlib
import datetime
import errno
import hashlib
import html
import json
import os
import re
import secrets
import stat
import sys
import tomllib
import unicodedata
from collections import Counter
from pathlib import Path

DISCLAIMER = ("Structural check only. It does not show that any statement is "
              "accurate or true.")
BANNER = "> PRACTICE SIMULATION: hypothetical, not actual experience."
MODES = ("grounded", "simulation", "knowledge", "analysis")
KINDS = ("identity", "experience", "accomplishment", "skill", "education",
         "certification")
TITLES = {
    "Fit assessment", "STAR drafts", "Talk track", "Matches", "Gaps",
    "Situation", "Task", "Action", "Result", "Architecture", "Implementation",
    "Configuration", "Troubleshooting", "Testing", "Security", "Monitoring",
    "Trade-offs", "Follow-up questions",
}

ID_PATTERN = r"F-[0-9]{4}"
HEX64 = re.compile(r"[0-9a-f]{64}")
ID_LINE = re.compile(rf'id *= *"({ID_PATTERN})"')
# The only form that can end a claim line.
FINAL_REFERENCE = re.compile(rf"\[{ID_PATTERN}(?: *, *{ID_PATTERN})*\]$")
# Every ID on a line is validated, so no bracket trick can hide one. Part of a
# longer word, such as a part number, is not an ID.
ANY_ID = re.compile(rf"(?<![A-Za-z0-9]){ID_PATTERN}(?![A-Za-z0-9])")
# R-01: text a Markdown viewer may hide from the person reviewing it.
RAW_HTML = re.compile(r"<[A-Za-z!?/]")
# F3-01: a formatting character becomes MARK instead of being deleted. MARK is
# skipped inside an ID and is a break beside one, so `**F**-0001` is still an
# ID and the `A` of `A_F-0001` is not joined to it.
MARK = "\0"
MARKED_ID = re.compile(r"(?<![A-Za-z0-9])F\0*-\0*[0-9]\0*[0-9]\0*[0-9]\0*[0-9]"
                       r"(?![A-Za-z0-9])")
DEFINITION = re.compile(
    r"(?:(?:[-*+]|[0-9]{1,9}[.)])[ \t]+)*\[(?:\\.|[^\\\]])*\]:")
# R-01b: a link or image can hide words in its label, address or title.
# Grounded documents allow none: no `](` (inline link or image), `![` (image)
# or `][` (reference link) anywhere in a line, not even escaped.
LINK = re.compile(r"\]\(|!\[|\]\[")
# RR-01: grounded documents are plain text. No character reference (`&#91;`,
# `&amp;`; a bare `&` as in R&D is fine), backslash escape or emphasis, code
# or strikethrough character, apart from a leading `* ` list marker.
ENTITY = re.compile(r"&(?:#|[A-Za-z0-9]+;)")
ESCAPE = re.compile(r"\\[!-/:-@\[-`{-~]")
FORMATTING = re.compile(r"[*_~`]")
# Characters Python calls printable that show nothing by themselves.
BLANK_GLYPHS = re.compile(
    "[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164"
    "\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")
# Joiners that some scripts need to spell words correctly.
JOINERS = "\u200c\u200d"
HEADING = re.compile(r"#{1,6} (.*)")
NOTES = ("> GAP:", "> TBD:", "> QUESTION:")

COMMON_FIELDS = {"schema", "id", "kind", "status", "sensitivity", "source"}
APPROVAL_FIELDS = {"source_sha256", "approved_on", "approval_sha256"}
REQUIRED_FIELDS = {
    "draft": COMMON_FIELDS,
    "approved": COMMON_FIELDS | APPROVAL_FIELDS,
    "retired": COMMON_FIELDS | APPROVAL_FIELDS | {"retired_on"},
}


class PathViolation(Exception):
    """A path is a symlink, is not the expected type or leaves its folder."""


class Refused(Exception):
    """`approve` or `retire` declined to act."""


class CouldNotRun(Refused):
    """The workspace could not be checked, so nothing was attempted."""


class NeedsAttention(OSError):
    """The fact was approved, but the owner must settle what is left."""


def show(text):
    """Escape anything that could disguise terminal output."""
    return "".join(
        c if c.isprintable() or c in "\n\t" else ascii(c)[1:-1] for c in text)


# --- Paths -------------------------------------------------------------------

def kind_of(path, folder=None):
    """Return 'file', 'dir', 'link', 'other' or None without following links.

    With `folder`, an open handle, `path` is a name inside it.
    """
    try:
        mode = os.lstat(path, dir_fd=folder).st_mode
    except (FileNotFoundError, NotADirectoryError):
        return None
    if stat.S_ISLNK(mode):
        return "link"
    if stat.S_ISREG(mode):
        return "file"
    if stat.S_ISDIR(mode):
        return "dir"
    return "other"


def managed_folder(root, *parts):
    """Return root/parts, or None if absent. Links and non-folders are rejected."""
    path = root
    for part in parts:
        path = path / part
        found = kind_of(path)
        if found is None:
            return None
        if found != "dir":
            raise PathViolation(f"{path.relative_to(root)}: not a real folder")
    return path


def require_single_name(name):
    """O_NOFOLLOW only protects the last component, so allow only one."""
    if name in ("", ".", "..") or "/" in name:
        raise PathViolation(f"{name}: not a single file name")


@contextlib.contextmanager
def open_folder(root, *parts):
    """Open root/parts from the top of the filesystem, following no link.

    `root` must already be resolved, so a link found anywhere on the way was
    put there afterwards.
    """
    steps = [*root.parts[1:], *parts]
    # O_PATH (Linux) passes through folders that may not be listed.
    passing = getattr(os, "O_PATH", os.O_RDONLY) | os.O_DIRECTORY
    listing = os.O_RDONLY | os.O_DIRECTORY
    handle = os.open(root.anchor, passing if steps else listing)
    try:
        for index, part in enumerate(steps):
            require_single_name(part)
            flags = listing if index == len(steps) - 1 else passing
            try:
                child = os.open(part, flags | os.O_NOFOLLOW, dir_fd=handle)
            except OSError as error:
                if error.errno not in (errno.ENOTDIR, errno.ELOOP):
                    raise
                name = root.anchor + "/".join(steps[:index + 1])
                raise PathViolation(f"{name}: not a real folder") from None
            os.close(handle)
            handle = child
        yield handle
    finally:
        os.close(handle)


def read_from(folder, name):
    """Read a regular file in an open folder, never following a link."""
    require_single_name(name)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        handle = os.open(name, flags, dir_fd=folder)
    except OSError as error:
        if error.errno != errno.ELOOP:
            raise
        raise PathViolation(f"{name}: symbolic link") from None
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            raise PathViolation(f"{name}: not a regular file")
        chunks = []
        while chunk := os.read(handle, 65536):
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(handle)


def read_inside(root, parts):
    with open_folder(root, *parts[:-1]) as folder:
        return read_from(folder, parts[-1])


# --- Records -----------------------------------------------------------------

def split_header(data):
    """Split bytes into (header lines, statement or None, problems)."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None, None, ["not UTF-8"]
    problems = []
    if text.startswith("﻿"):
        problems.append("starts with a byte-order mark")
    text = text.replace("\r\n", "\n")
    if "\r" in text:
        problems.append("contains a CR not followed by LF")
    lines = text.split("\n")
    if lines[0] != "+++":
        return None, None, problems + ["no opening header delimiter"]
    if "+++" not in lines[1:]:
        return lines[1:], None, problems + ["header is not closed"]
    end = lines.index("+++", 1)
    return lines[1:end], "\n".join(lines[end + 1:]), problems


def read_record(path):
    """Return (header, statement) with LF endings, or raise ValueError."""
    header_lines, statement, problems = split_header(Path(path).read_bytes())
    if problems:
        raise ValueError(problems[0])
    return tomllib.loads("\n".join(header_lines)), statement


def shows(c):
    """True if `c` shows something by itself."""
    return (c.isprintable() and not c.isspace()
            and unicodedata.category(c) not in ("Mn", "Me")
            and not BLANK_GLYPHS.match(c))


def is_blank(text):
    """True if `text` has no character that would show."""
    return not any(shows(c) for c in text)


def is_hidden(c):
    """An invisible format character or blank glyph, as banned in grounded."""
    return ((unicodedata.category(c) == "Cf" and c not in JOINERS)
            or BLANK_GLYPHS.match(c) is not None)


def flattened(text, references="decoded"):
    """`text` with invisible characters removed and backslashes and
    formatting characters replaced by MARK. Nothing else is changed, so no
    run of text can drop out of the ID scan (F3-01).

    Character references are "decoded", left "literal" (as a viewer shows
    them inside inline code), or reduced to "id-characters": each becomes
    the character it stands for if that is F, - or a digit, and MARK
    otherwise. In that last form a reference can complete an ID but never
    join or hide one, whether a viewer decodes it or not.
    """
    if references == "decoded":
        text = html.unescape(text)
    elif references == "id-characters":
        text = REFERENCE.sub(id_character_or_mark, text)
    return "".join(MARK if c in "\\*_~`" else c for c in text
                   if shows(c) or c.isspace() or c == MARK)


# A character reference as Markdown reads one: always ending in `;`.
REFERENCE = re.compile(
    r"&(?:#[0-9]{1,7}|#[xX][0-9A-Fa-f]{1,6}|[A-Za-z][A-Za-z0-9]{0,31});")
ID_CHARACTERS = frozenset("F-0123456789")


def id_character_or_mark(match):
    decoded = html.unescape(match.group())
    if decoded == match.group():  # not a known reference: text as written
        return decoded
    return decoded if decoded in ID_CHARACTERS else MARK


def shown(text):
    """Roughly what a Markdown viewer shows: flattened, after removing HTML
    comments and tags. A tag starts with a letter, `/`, `!` or `?`, as in
    RAW_HTML, so `<5 ... >` is text, not a tag.

    Neither form is a renderer, and neither is used to accept anything: an
    ID found in them and not in the raw text is a finding, never a citation.
    """
    return flattened(re.sub(r"<!--.*?-->|<[A-Za-z!?/][^<>]*>", "", text))


def marked_ids(text):
    """The IDs in a flattened or shown form, with MARK taken out."""
    return [found.replace(MARK, "") for found in MARKED_ID.findall(text)]


def disguised_ids(line, references):
    """IDs in any derived form of `line` beyond those written plainly in it.

    The forms disagree on purpose: an ID seen in any of them is reported.
    """
    found = Counter()
    for form in (flattened(line), flattened(line, "literal"),
                 flattened(line, "id-characters"), shown(line)):
        found |= Counter(marked_ids(form))
    return list((found - Counter(references)).elements())


def field_problems(header, statement, folder):
    problems = []
    status = header.get("status")
    if not isinstance(status, str) or status not in REQUIRED_FIELDS:
        return ["status is missing or unknown"]
    required = REQUIRED_FIELDS[status]
    allowed = required | {"supersedes"}
    problems += [f"missing field {name}" for name in sorted(required - set(header))]
    problems += [f"unexpected field {show(name)}"
                 for name in sorted(set(header) - allowed)]

    def check(name, valid):
        if name in header and name in allowed and not valid(header[name]):
            problems.append(f"invalid value for {name}")

    def matches(pattern):
        return lambda v: isinstance(v, str) and re.fullmatch(pattern, v) is not None

    check("schema", lambda v: type(v) is int and v == 1)
    check("id", matches(ID_PATTERN))
    check("kind", lambda v: v in KINDS)
    check("sensitivity", lambda v: v in ("shareable", "private"))
    check("source", lambda v: isinstance(v, str))
    check("supersedes", matches(ID_PATTERN))
    check("source_sha256", matches(HEX64))
    check("approval_sha256", matches(HEX64))
    check("approved_on", lambda v: type(v) is datetime.date)
    check("retired_on", lambda v: type(v) is datetime.date)

    fits = status == "draft" if folder == "drafts" else status != "draft"
    if not fits:
        problems.append(f"status {status} does not belong in {folder}/")
    if is_blank(statement):
        problems.append("statement is empty")
    return problems


def digest(header, statement):
    """The approval digest of a parsed header and an LF statement."""
    data = {
        name: value.isoformat() if type(value) is datetime.date else value
        for name, value in header.items() if name != "approval_sha256"
    }
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"))
    canonical += "\n" + statement.strip(" \t\n")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class Record:
    def __init__(self, path, folder, data):
        self.path = path
        self.folder = folder
        self.name = f"{folder}/{path.name}"
        self.data = data
        self.header = None
        self.statement = None
        self.findings = []  # (rule, reason)
        self.file_id = None
        if re.fullmatch(ID_PATTERN, path.stem):
            self.file_id = path.stem
        self.read_id = None
        if data is not None:
            self._parse()
        if self.file_id is None:
            self.add("V-02", "file name is not F-NNNN.md")
        elif self.read_id and self.read_id != self.file_id:
            self.add("V-02", f"file name differs from id {self.read_id}")

    def add(self, rule, reason):
        self.findings.append((rule, reason))

    def rules(self):
        return {rule for rule, _ in self.findings}

    def claimed(self):
        return {i for i in (self.file_id, self.read_id) if i}

    def _parse(self):
        lines, statement, problems = split_header(self.data)
        header = None
        if lines is not None:
            if statement is not None:
                try:
                    header = tomllib.loads("\n".join(lines))
                except (ValueError, RecursionError):
                    problems.append("header is not valid TOML")
            if header is None:
                self.read_id = scan_for_id(lines, closed=statement is not None)
        if header is not None:
            found = header.get("id")
            if isinstance(found, str) and re.fullmatch(ID_PATTERN, found):
                self.read_id = found
            if not one_assignment_per_line(lines):
                problems.append("header is not one `key = value` per line")
            problems += field_problems(header, statement, self.folder)
        self.header, self.statement = header, statement
        for problem in problems:
            self.add("V-01", problem)


def line_key(line):
    """The key of a line that is one complete `key = value`, else None."""
    try:
        parsed = tomllib.loads(line.rstrip("\r"))
    except (ValueError, RecursionError):
        return None
    if len(parsed) != 1:
        return None
    (key, value), = parsed.items()
    return None if isinstance(value, dict) else key


def one_assignment_per_line(lines):
    """True if `approve` and `retire` can rewrite this header line by line."""
    return all(line_key(line) is not None for line in lines
               if line.strip() and not line.strip().startswith("#"))


def scan_for_id(lines, closed):
    """Read the id from a header that does not parse, only if unambiguous."""
    if not closed:
        blank = next((i for i, line in enumerate(lines) if not line.strip()),
                     len(lines))
        lines = lines[:blank]
    found = [m.group(1) for line in lines
             if (m := ID_LINE.fullmatch(line.rstrip(" \t")))]
    return found[0] if len(found) == 1 else None


def source_problem(root, source, expected_sha256=None):
    """Return (problem or None, source bytes or None). Never follows links."""
    parts = source.split("/")
    if (len(parts) < 3 or parts[:2] != ["profile", "sources"] or "\\" in source
            or "\0" in source or any(p in ("", ".", "..") for p in parts)):
        return "source is not a file inside profile/sources/", None
    if not parts[-1].endswith((".md", ".txt")):
        return "source is not a .md or .txt file", None
    try:
        data = read_inside(root, parts)
    except FileNotFoundError:
        return "source is missing", None
    except PathViolation:
        return "source is a link or is not a regular file", None
    except OSError:
        return "source cannot be read", None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return "source is not UTF-8", data
    if is_blank(text):
        return "source is empty", data
    if expected_sha256 and hashlib.sha256(data).hexdigest() != expected_sha256:
        return "source changed since approval", data
    return None, data


RECORD_FOLDERS = (("facts", ""), ("drafts", "F-"))


def record_names(folder, prefix):
    return [name for name in sorted(os.listdir(folder))
            if name.startswith(prefix) and name.endswith(".md")]


def listed_records(root, problems):
    """The record names present now, for noticing a change during a check."""
    names = []
    for folder, prefix in RECORD_FOLDERS:
        try:
            with open_folder(root, folder) as handle:
                names += [f"{folder}/{n}" for n in record_names(handle, prefix)]
        except FileNotFoundError:
            continue
        except PathViolation as error:
            problems.append(str(error))
        except OSError:
            problems.append(f"{folder}/: cannot be listed")
    return names


def load_records(root, problems):
    """Read every record and apply V-01 to V-05."""
    records = []
    try:
        with open_folder(root, "profile", "sources"):
            pass
    except FileNotFoundError:
        pass
    except (PathViolation, OSError) as error:
        problems.append(str(error))
    for folder, prefix in RECORD_FOLDERS:
        try:
            with open_folder(root, folder) as handle:
                for name in record_names(handle, prefix):
                    data = None
                    try:
                        data = read_from(handle, name)
                    except PathViolation as error:
                        problems.append(f"{folder}/{error}")
                    except OSError:
                        problems.append(f"{folder}/{name}: cannot be read")
                    record = Record(root / folder / name, folder, data)
                    if data is None:
                        record.add("V-01", "record was not read")
                    records.append(record)
        except FileNotFoundError:
            continue
        except PathViolation as error:
            problems.append(str(error))
        except OSError:
            problems.append(f"{folder}/: cannot be listed")

    check_duplicates(records)
    by_fact_file = {r.file_id: r for r in records
                    if r.folder == "facts" and r.file_id}
    for record in records:
        if "V-01" in record.rules():
            continue
        header = record.header
        if header["status"] != "draft":
            if digest(header, record.statement) != header["approval_sha256"]:
                record.add("V-03", "approval digest does not match: "
                           "edited after approval")
            problem, _ = source_problem(
                root, header["source"], header["source_sha256"])
            if problem:
                record.add("V-04", problem)
        check_supersedes(record, by_fact_file)
    return records


def check_duplicates(records):
    claims = {}
    for record in records:
        for fact_id in record.claimed():
            claims.setdefault(fact_id, []).append(record)
    for fact_id, claimers in sorted(claims.items()):
        if len(claimers) > 1:
            for record in claimers:
                record.add("V-02", f"ID {fact_id} is claimed by two records")


def check_supersedes(record, by_fact_file):
    old_id = record.header.get("supersedes")
    if old_id is None:
        return
    old = by_fact_file.get(old_id)
    if old_id in record.claimed():
        record.add("V-05", "supersedes itself")
    elif old is None:
        record.add("V-05", f"supersedes {old_id}, which has no record in facts/")
    elif (record.header["status"] == "approved" and old.header is not None
          and old.header.get("status") == "approved"):
        record.add("V-05", f"both this fact and {old_id} are approved")
        if "V-01" not in old.rules():
            old.add("V-05", "this fact and its replacement are both approved")


def index_facts(records):
    index = {}
    for record in records:
        for fact_id in record.claimed():
            index.setdefault(fact_id, []).append(record)
    return index


def is_eligible(claimers):
    return (len(claimers) == 1 and claimers[0].folder == "facts"
            and not claimers[0].findings
            and claimers[0].header["status"] == "approved")


# --- Documents ---------------------------------------------------------------

def required_mode(parts):
    """`parts` is the document path below prep/."""
    if parts in (("fit.md",), ("star.md",)):
        return "grounded"
    if len(parts) > 2 and parts[0] == "talk-tracks":
        if parts[1] in ("grounded", "simulation", "knowledge"):
            return parts[1]
    return "analysis"


def check_document(data, parts, facts):
    """Return (status, findings) for the bytes of one document."""
    findings = []

    def done(status=None):
        if status is None:
            status = "failed" if findings else "not-line-checked"
        return status, findings

    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return done("could-not-check")
    lines, body, problems = split_header(data)
    header = None
    if not problems:
        try:
            header = tomllib.loads("\n".join(lines))
        except (ValueError, RecursionError):
            problems = ["header is not valid TOML"]
    if header is not None:
        mode = header.get("mode")
        if set(header) - {"mode", "topic"}:
            problems.append("header has an unknown field")
        if not isinstance(header.get("topic", ""), str):
            problems.append("topic is not text")
        if not isinstance(mode, str) or mode not in MODES:
            problems.append("mode is missing or unknown")
        elif mode != required_mode(parts):
            problems.append(f"mode {mode} does not fit this location, which "
                            f"requires {required_mode(parts)}")
        # The raw lines catch comments; the parsed topic catches escapes.
        if any(ANY_ID.search(text)
               for text in [*lines, str(header.get("topic", ""))]):
            problems.append("header names a fact ID")
    if problems:
        findings += [("V-06", problem) for problem in problems]
        return done("failed")

    lines = [(number, line.strip())
             for number, line in enumerate(body.split("\n"), len(lines) + 3)
             if line.strip()]
    claims = notes = other = 0
    for number, line in lines:
        references = ANY_ID.findall(line)
        disguised = disguised_ids(line, references)
        if mode in ("grounded", "analysis"):
            for fact_id in references + disguised:
                if not is_eligible(facts.get(fact_id, [])):
                    findings.append(("V-08", f"line {number}: {fact_id} is not "
                                             "an eligible approved fact"))
        elif references or disguised:
            findings.append(("V-10", f"line {number}: fact reference in a "
                                     f"{mode} document"))
        if mode != "grounded":
            continue
        for fact_id in references + disguised:
            if any(r.header and r.header.get("sensitivity") == "private"
                   for r in facts.get(fact_id, [])):
                findings.append(("V-09", f"line {number}: {fact_id} is private"))
        heading = HEADING.fullmatch(line)
        title = heading.group(1).strip() if heading else None
        if title is not None and (title in TITLES
                                  or re.fullmatch(r"Story [0-9]+", title)):
            continue
        other += 1
        final = FINAL_REFERENCE.search(line)
        if "```" in line or "~~~" in line:
            findings.append(("V-07", f"line {number}: code fence"))
        elif disguised:
            findings.append(("V-07", f"line {number}: a fact ID written in a "
                                     "disguised form; write it as [F-NNNN]"))
        elif RAW_HTML.search(line):
            findings.append(("V-07", f"line {number}: HTML or an unfilled "
                                     "<placeholder>"))
        elif DEFINITION.match(line):
            findings.append(("V-07", f"line {number}: a definition line is "
                                     "hidden when shown"))
        elif LINK.search(line):
            findings.append(("V-07", f"line {number}: a Markdown link or image "
                                     "can hide words"))
        elif ENTITY.search(line):
            findings.append(("V-07", f"line {number}: an HTML character "
                                     "reference; write the character itself"))
        elif ESCAPE.search(line):
            findings.append(("V-07", f"line {number}: a backslash escape"))
        elif FORMATTING.search(line[2:] if line.startswith("* ") else line):
            findings.append(("V-07", f"line {number}: Markdown formatting "
                                     "(*, _, ~ or a backtick)"))
        elif any(is_hidden(c) for c in line):
            findings.append(("V-07", f"line {number}: an invisible or filler "
                                     "character"))
        elif line.startswith(NOTES):
            notes += 1
        elif (heading is None and not line.startswith((">", "#")) and final
              and has_words(html.unescape(line[:final.start()]))):
            claims += 1
        else:
            findings.append(("V-07", f"line {number}: not a claim with a final "
                                     "reference, a listed heading or a marked note"))

    if mode == "grounded":
        if not other:
            findings.append(("V-11", "no claim and no marked note"))
        if findings:
            return done("failed")
        return done("passed" if claims else "not-applicable")
    if mode == "simulation" and (not lines or lines[0][1] != BANNER):
        findings.append(("V-10", "the practice banner is not the first line"))
    return done()


def is_letter(c):
    """A letter that shows as one: not a number, modifier letter, superscript
    or subscript form, or blank glyph (F3-02)."""
    return (unicodedata.category(c) in ("Lu", "Ll", "Lt", "Lo")
            and not unicodedata.decomposition(c).startswith(("<super>",
                                                             "<sub>"))
            and not BLANK_GLYPHS.match(c))


def has_words(text):
    """Two letters in a row, so a checkbox, bullet, number or filler is not a
    claim. Combining marks and modifier letters are skipped, so Hindi vowel
    signs and the Japanese long-vowel mark do not separate letters."""
    run = 0
    for c in text:
        category = unicodedata.category(c)
        if category[0] == "M" or category == "Lm":
            continue
        run = run + 1 if is_letter(c) else 0
        if run == 2:
            return True
    return False


def document_parts(relative):
    """Path below prep/, or None if `relative` is not a preparation document."""
    parts = relative.parts
    if (len(parts) < 4 or parts[0] != "opportunities" or parts[2] != "prep"
            or relative.suffix != ".md"):
        return None
    return parts[3:]


def folder_entries(root, parts):
    """(name, kind) for each entry of root/parts, all seen through one handle."""
    with open_folder(root, *parts) as handle:
        return [(name, kind_of(name, handle))
                for name in sorted(os.listdir(handle))]


def find_documents(root, problems):
    """Every *.md under opportunities/*/prep/, as workspace-relative paths."""
    found = []

    def entries(parts):
        try:
            return folder_entries(root, parts)
        except PathViolation:
            problems.append(f"{'/'.join(parts)}: not a real folder")
        except OSError:
            problems.append(f"{'/'.join(parts)}: cannot be listed")
        return []

    def walk(parts):
        for name, kind in entries(parts):
            relative = "/".join((*parts, name))
            if kind == "link":
                problems.append(f"{relative}: symbolic link")
            elif kind == "dir":
                walk((*parts, name))
            elif kind is None:
                problems.append(f"{relative}: disappeared during the check")
            elif name.endswith(".md"):
                if kind == "file":
                    found.append(Path(relative))
                else:
                    problems.append(f"{relative}: not a regular file")

    try:
        present = kind_of(root / "opportunities")
    except OSError:  # F3-06: e.g. a workspace without search permission
        problems.append("opportunities: cannot be listed")
        return found
    if present is None:
        return found
    for name, kind in entries(("opportunities",)):
        if kind == "file":
            continue
        if kind != "dir":
            problems.append(f"opportunities/{name}: not a real folder")
            continue
        prep = dict(entries(("opportunities", name))).get("prep", "absent")
        if prep == "dir":
            walk(("opportunities", name, "prep"))
        elif prep != "absent":
            problems.append(f"opportunities/{name}/prep: not a real folder")
    return found


def named_document(root, argument, given_root):
    """Turn a FILE argument into a safe workspace-relative path."""
    # Refuse anything abspath would silently change into another path.
    if ".." in Path(argument).parts or argument.endswith(("/", "/.")):
        raise PathViolation(f"{argument}: give the file path without `..` or a "
                            "trailing slash")
    bases = (root, Path(os.path.abspath(given_root)))
    candidates = [Path(os.path.abspath(argument))]
    if not os.path.isabs(argument) and not os.path.lexists(argument):
        candidates = [Path(os.path.abspath(root / argument))]
    for candidate in candidates:
        for base in bases:
            if candidate.is_relative_to(base):
                relative = candidate.relative_to(base)
                if document_parts(relative) is None:
                    raise PathViolation(f"{argument}: not a .md file under a "
                                        "prep/ folder")
                managed_folder(root, *relative.parts[:-1])
                if kind_of(root / relative) != "file":
                    raise PathViolation(f"{argument}: missing or not a "
                                        "regular file")
                return relative
    raise PathViolation(f"{argument}: outside the workspace")


# --- check -------------------------------------------------------------------

class Report:
    def __init__(self):
        self.findings = []   # (path, rule, reason)
        self.problems = []   # things that could not be checked
        self.documents = []  # (path, sha256 or None, status)

    def rules(self):
        return {rule for _, rule, _ in self.findings}

    def statuses(self):
        return {path: status for path, _, status in self.documents}

    def exit_code(self):
        if self.problems:
            return 2
        if self.findings:
            return 1
        return 0 if "passed" in self.statuses().values() else 2


def check(workspace, files=()):
    """Read-only check of a workspace. Returns a Report."""
    report = Report()
    root = Path(workspace).resolve()
    if not root.is_dir():
        report.problems.append(f"{workspace}: no workspace")
        return report

    records = load_records(root, report.problems)
    for record in records:
        report.findings += [(record.name, rule, reason)
                            for rule, reason in record.findings]
    facts = index_facts(records)

    if files:
        documents = []
        for argument in files:
            try:
                documents.append(named_document(root, argument, workspace))
            except (PathViolation, OSError) as error:
                report.problems.append(str(error))
    else:
        documents = find_documents(root, report.problems)

    for relative in documents:
        name = relative.as_posix()
        try:
            data = read_inside(root, relative.parts)
        except (PathViolation, OSError):
            report.problems.append(f"{name}: cannot be read")
            report.documents.append((name, None, "could-not-check"))
            continue
        status, findings = check_document(data, document_parts(relative), facts)
        if status == "could-not-check":
            report.problems.append(f"{name}: not UTF-8")
        report.documents.append((name, hashlib.sha256(data).hexdigest(), status))
        report.findings += [(name, rule, reason) for rule, reason in findings]

    # A second listing: anything added, removed or missed must not go unsaid,
    # and neither may a problem that only the second listing meets (R-06).
    again = []
    changed = listed_records(root, again) != [r.name for r in records]
    if not files:
        changed = find_documents(root, again) != documents or changed
    report.problems += [p for p in dict.fromkeys(again)
                        if p not in report.problems]
    if changed:
        report.problems.append(
            "the workspace changed during the check; run it again")
    return report


def print_report(report, out=print):
    for problem in report.problems:
        out(show(f"could not check: {problem}"))
    for path, rule, reason in report.findings:
        out(show(f"{path}: {rule}: {reason}"))
    for path, sha256, status in report.documents:
        out(show(f"{status:16} {path}  sha256={sha256 or 'unread'}"))
    statuses = list(report.statuses().values())
    out(f"{len(report.documents)} documents, {statuses.count('passed')} passed, "
        f"{len(report.findings)} findings, {len(report.problems)} not checked")
    if not report.problems and not report.findings and report.exit_code() == 2:
        out("No grounded claim was checked. This is not a pass.")
    out(DISCLAIMER)


# --- approve and retire ------------------------------------------------------

def open_record(root, folder, fact_id):
    """Load all records and return (records, the one named folder/ID.md)."""
    problems = []
    records = load_records(root, problems)
    if problems:
        raise CouldNotRun("cannot check the workspace: " + "; ".join(problems))
    if kind_of(root / folder) is None:
        raise CouldNotRun(f"there is no {folder}/ folder")
    for record in records:
        if record.folder == folder and record.path.name == f"{fact_id}.md":
            return records, record
    raise Refused(f"{folder}/{fact_id}.md does not exist")


def set_header_lines(data, values):
    """Change or add only the given header lines; keep every other byte."""
    lines = data.decode("utf-8").split("\n")
    ending = "\r" if lines[0].endswith("\r") else ""
    end = next(i for i in range(1, len(lines)) if lines[i].rstrip("\r") == "+++")
    for key, value in values.items():
        for index in range(1, end):
            if line_key(lines[index]) == key:
                own = "\r" if lines[index].endswith("\r") else ""
                lines[index] = f"{key} = {value}{own}"
                break
        else:
            lines.insert(end, f"{key} = {value}{ending}")
            end += 1
    return "\n".join(lines).encode("utf-8")


def rewritten(record, changes):
    """Return new bytes for `record` with `changes`, verified by reparsing."""
    literals = {
        key: value.isoformat() if type(value) is datetime.date
        else json.dumps(value)
        for key, value in changes.items()
    }
    data = set_header_lines(record.data, literals)
    header_lines, statement, problems = split_header(data)
    try:
        header = tomllib.loads("\n".join(header_lines))
    except (ValueError, RecursionError):
        header = None
    if problems or header != {**record.header, **changes} \
            or statement != record.statement:
        raise Refused("the header cannot be rewritten safely; keep one "
                      "`key = value` per line")
    return data


RECOVERY = "recovery"


def set_aside(root, drafts, name):
    """Move drafts/<name> into recovery/ under an unused name.

    Returns the kept name, or None if the draft is gone. One rename moves
    whatever the draft is at that instant, so a later edit is moved with it,
    never deleted. Nothing in recovery/ is ever overwritten or removed by
    this tool.
    """
    with open_folder(root) as top:
        try:
            os.mkdir(RECOVERY, 0o700, dir_fd=top)
        except FileExistsError:
            pass
    stem = name.removesuffix(".md")
    with open_folder(root, RECOVERY) as recovery:
        for number in range(1, 100):
            kept = f"{stem}.draft{'' if number == 1 else f'-{number}'}.md"
            if kind_of(kept, recovery) is not None:
                continue
            try:
                os.rename(name, kept, src_dir_fd=drafts, dst_dir_fd=recovery)
            except FileNotFoundError:
                return None
            return kept
    raise OSError(f"{RECOVERY}/ has no free name for {stem}")


def discard(folder, name):
    """Remove a working file. Returns its name if it could not be removed."""
    try:
        os.unlink(name, dir_fd=folder)
    except FileNotFoundError:
        pass
    except OSError:
        return name
    return None


def publish(folder, name, data, mode, previous=None):
    """Write `name` in an open folder all at once, then confirm its content.

    Without `previous`, an existing file is never overwritten. With it, the
    file being replaced is kept under another name until both the new content
    and the replaced content are confirmed. Returns the name of a working file
    that could not be removed, or None.
    """
    temporary = f".{name}.{secrets.token_hex(8)}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    handle = os.open(temporary, flags, 0o600, dir_fd=folder)
    leftover = None
    kept = None
    if previous is not None:
        kept = f".{name}.{secrets.token_hex(8)}.previous"
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        if kept:
            os.link(name, kept, src_dir_fd=folder, dst_dir_fd=folder,
                    follow_symlinks=False)
            try:
                os.replace(temporary, name,
                           src_dir_fd=folder, dst_dir_fd=folder)
            except OSError:
                discard(folder, kept)
                raise
        else:
            os.link(temporary, name, src_dir_fd=folder, dst_dir_fd=folder)
    finally:
        # A cleanup problem must not hide whether publication happened.
        leftover = discard(folder, temporary)
    try:
        written = read_from(folder, name)
    except (PathViolation, OSError):
        written = None
    if written != data:
        raise OSError(
            f"facts/{name} changed while it was being written. Do not trust "
            + (f"it: the record it replaced is kept at facts/{kept}" if kept
               else "it: delete it; the draft was kept"))
    if kept:
        if read_from(folder, kept) != previous:
            raise OSError(
                f"facts/{name} changed while it was being retired; the version "
                f"that was replaced is kept at facts/{kept}. Compare the two")
        leftover = discard(folder, kept) or leftover
    return leftover


def warn_leftover(leftover, out):
    if leftover:
        out(show(f"Warning: could not remove facts/{leftover}; delete it."))


def file_mode(folder, name):
    return stat.S_IMODE(
        os.stat(name, dir_fd=folder, follow_symlinks=False).st_mode)


def confirm(fact_id, ask, action):
    try:
        answer = ask(f"Type {fact_id} to {action}, anything else cancels: ")
    except (KeyboardInterrupt, EOFError):
        answer = None
    if answer != fact_id:
        raise Refused("cancelled; nothing changed")


def approvable(root, fact_id):
    """Return (draft, source bytes) if the draft may be approved now."""
    records, draft = open_record(root, "drafts", fact_id)
    if kind_of(root / "facts") != "dir":
        raise CouldNotRun("there is no facts/ folder")
    if kind_of(root / "facts" / f"{fact_id}.md") is not None:
        raise Refused(f"facts/{fact_id}.md already exists")
    blocking = [reason for rule, reason in draft.findings
                if rule in ("V-01", "V-02")]
    if blocking:
        raise Refused("the draft is not valid: " + "; ".join(blocking))
    problem, source = source_problem(root, draft.header["source"])
    if problem:
        raise Refused(problem)
    old_id = draft.header.get("supersedes")
    if old_id:
        old = next((r for r in records if r.folder == "facts"
                    and r.file_id == old_id), None)
        if old is None:
            raise Refused(f"superseded fact {old_id} is not in facts/")
        if old.rules() & {"V-01", "V-02"}:
            raise Refused(f"superseded fact {old_id} is not a valid record; "
                          "restore it from backup")
        if old.header.get("status") != "retired":
            raise Refused(f"retire {old_id} first")
    return draft, source


def approve(root, fact_id, ask=input, out=print):
    """Move drafts/ID.md to facts/ID.md after the owner confirms it."""
    root = Path(root).resolve()
    draft, source = approvable(root, fact_id)
    header = draft.header
    name = f"{fact_id}.md"

    out(show(draft.data.decode("utf-8").replace("\r\n", "\n")))
    out(show(f"Source: {header['source']}"))
    text = source.decode("utf-8").replace("\r\n", "\n")
    if len(text.splitlines()) < 40:
        out("--- source text ---")
        out(show(text.rstrip("\n")))
        out("--- end of source ---")
    else:
        out("The source has 40 lines or more. Read it before approving.")
    confirm(fact_id, ask, "approve this fact")

    # Every precondition again: anything may have changed during the prompt.
    again, source_again = approvable(root, fact_id)
    if again.data != draft.data or source_again != source:
        raise Refused("the draft or source changed; nothing was approved")
    changes = {
        "status": "approved",
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "approved_on": datetime.date.today(),
    }
    changes["approval_sha256"] = digest({**header, **changes}, draft.statement)
    data = rewritten(draft, changes)
    with open_folder(root, "facts") as facts, \
            open_folder(root, "drafts") as drafts:
        try:
            leftover = publish(facts, name, data, file_mode(drafts, name))
        except FileExistsError:
            raise Refused(f"facts/{name} already exists") from None
        warn_leftover(leftover, out)
        # R-07: the draft is moved aside and compared, never deleted.
        try:
            kept = set_aside(root, drafts, name)
        except KeyboardInterrupt:  # F3-03: the fact is already approved
            raise NeedsAttention(
                f"facts/{name} was approved, but moving the draft to "
                f"{RECOVERY}/ was interrupted. It is in drafts/{name} or "
                f"{RECOVERY}/: compare it with the fact") from None
        except (PathViolation, OSError) as error:
            raise NeedsAttention(
                f"facts/{name} was approved, but the draft could not be moved "
                f"to {RECOVERY}/ ({error}). It is still there: compare it with "
                f"the fact, then delete drafts/{name}") from None
    if kept is None:
        out(f"Approved: facts/{name}. The draft had already been removed.")
        return
    # F3-03: the move happened; only checking the moved copy can fail now.
    try:
        with open_folder(root, RECOVERY) as recovery:
            moved = read_from(recovery, kept)
    except (PathViolation, OSError, KeyboardInterrupt) as error:
        reason = ("interrupted" if isinstance(error, KeyboardInterrupt)
                  else error)
        raise NeedsAttention(
            f"facts/{name} was approved and the draft was moved to "
            f"{RECOVERY}/{kept}, but that copy could not be read back to "
            f"confirm it is the version you approved ({reason}). Compare it "
            f"with the fact yourself") from None
    if moved != draft.data:
        raise NeedsAttention(
            f"facts/{name} was approved from the draft as you confirmed it, "
            f"but the draft changed afterwards. That changed version is kept "
            f"at {RECOVERY}/{kept}. Compare the two")
    out(f"Approved: facts/{name}")
    out(show(f"The draft is kept at {RECOVERY}/{kept}. Delete it when you no "
             "longer need it."))


def retire(root, fact_id, ask=input, out=print):
    """Retire an approved fact. A damaged one keeps its old hashes."""
    root = Path(root).resolve()
    _, fact = open_record(root, "facts", fact_id)
    if "V-01" in fact.rules():
        raise Refused("the record is not valid: restore it from backup")
    if fact.header["status"] != "approved":
        raise Refused("only an approved fact can be retired")
    damage = [reason for rule, reason in fact.findings
              if rule in ("V-03", "V-04")]

    out(show(fact.data.decode("utf-8").replace("\r\n", "\n")))
    if damage:
        out("WARNING: this record fails its integrity check:")
        for reason in damage:
            out(show(f"  {reason}"))
        out("Retiring it keeps the old hashes, so `check` will keep reporting "
            "it until you restore it from backup.")
    confirm(fact_id, ask, "retire this fact (this is final)")

    _, again = open_record(root, "facts", fact_id)
    if again.data != fact.data or again.findings != fact.findings:
        raise Refused("the record or its source changed; nothing was retired")
    changes = {"status": "retired", "retired_on": datetime.date.today()}
    if not damage:
        changes["approval_sha256"] = digest(
            {**fact.header, **changes}, fact.statement)
    data = rewritten(fact, changes)
    name = f"{fact_id}.md"
    with open_folder(root, "facts") as facts:
        if read_from(facts, name) != fact.data:
            raise Refused("the record changed; nothing was retired")
        leftover = publish(facts, name, data, file_mode(facts, name),
                           previous=fact.data)
    warn_leftover(leftover, out)
    out(f"Retired: facts/{fact_id}.md")


# --- Command line ------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(prog="claims.py", description=DISCLAIMER)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("check", "check facts and documents (read-only)"),
                       ("approve", "approve a draft fact (owner only)"),
                       ("retire", "retire an approved fact (owner only)")):
        command = commands.add_parser(name, help=text)
        command.add_argument("--workspace", required=True)
        if name == "check":
            command.add_argument("files", nargs="*", metavar="FILE")
        else:
            command.add_argument("fact_id", metavar="F-NNNN")
    args = parser.parse_args(argv)
    if not hasattr(os, "O_NOFOLLOW"):
        print("could not run: this needs Linux or macOS")
        return 2

    if args.command == "check":
        report = check(args.workspace, args.files)
        print_report(report)
        return report.exit_code()

    root = Path(args.workspace).resolve()
    if not root.is_dir():
        print("could not run: no workspace")
        return 2
    if not re.fullmatch(ID_PATTERN, args.fact_id):
        print("could not run: the ID must look like F-0001")
        return 2
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print(f"could not run: {args.command} needs an interactive terminal")
        return 2
    action = approve if args.command == "approve" else retire
    try:
        action(root, args.fact_id)
    except (CouldNotRun, PathViolation) as error:
        print(show(f"could not run: {error}"))
        return 2
    except NeedsAttention as error:
        print(show(f"APPROVED, NEEDS YOUR ATTENTION: {error}"))
        return 2
    except Refused as error:
        print(show(f"refused: {error}"))
        return 1
    except KeyboardInterrupt:
        print("\ninterrupted; the change may have been made. Look in facts/, "
              f"drafts/ and {RECOVERY}/, then run `check`.")
        return 2
    except OSError as error:
        print(show(f"could not run: {error}"))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
