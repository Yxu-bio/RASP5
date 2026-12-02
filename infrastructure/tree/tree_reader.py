import re
from io import StringIO
from pathlib import Path

from domain.models.tree_collection import TreeCollection, TreeCollectionEntry


class MultipleTreesError(ValueError):
    def __init__(self):
        super().__init__(
            "This file contains multiple trees, not a single reference tree.\n"
            "Choose a single-tree file (for example, the MCC tree) for Import Tree.\n"
            "For posterior-tree analysis, use Data > Import by Type > Tree Set.\n"
            "No tree was imported; the first tree was not selected automatically.")


class TreeReader:
    def read_text(self, file_path: str) -> str:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Tree file does not exist: {file_path}")

        text = path.read_text(encoding="utf-8-sig").strip()
        if not text:
            raise ValueError("The tree file is empty.")

        return text

    def standalone_members(self, file_path):
        """Yield single-tree files without reserializing topology or branch lengths."""
        with Path(file_path).open(encoding="utf-8-sig") as stream:
            nexus = stream.read(4096).lstrip().upper().startswith("#NEXUS")
            stream.seek(0)
            records = self._iter_newick_records(stream)
            if not nexus:
                for i, record in enumerate(records, 1):
                    yield "tree %d" % i, ".nwk", record
                return
            common, members = [], []
            for record in records:
                if self._nexus_command(record) in ("tree", "utree"):
                    name, _ = self._tree_declaration(record)
                    members.append((len(common), name, record))
                else:
                    common.append(record)
            if not members:
                raise ValueError("No tree definitions were found in the NEXUS file.")
            for pos, name, record in members:
                yield name, ".nex", "\n".join([*common[:pos], record, *common[pos:]])

    def read_newick(self, file_path: str) -> str:
        with Path(file_path).open(encoding="utf-8-sig") as stream:
            records = self._iter_newick_records(stream)
            first = next(records, None)
            if first is None:
                raise ValueError("The tree file is empty.")
            if next(records, None) is not None:
                raise MultipleTreesError()
            return first

    def _iter_newick_records(self, stream):
        """Separate records without interpreting branch lengths or taxon names."""
        buffer = []
        quote = ""
        comment_depth = 0
        has_content = False
        for chunk in iter(lambda: stream.read(65536), ""):
            for char in chunk:
                buffer.append(char)
                if comment_depth:
                    if char == "[":
                        comment_depth += 1
                    elif char == "]":
                        comment_depth -= 1
                elif quote:
                    if char == quote:
                        quote = ""
                elif char == "[":
                    comment_depth = 1
                elif char in ("'", '"'):
                    quote = char
                    has_content = True
                elif char == ";":
                    yield "".join(buffer).strip()
                    buffer = []
                    has_content = False
                elif not char.isspace():
                    has_content = True
        if has_content or quote or comment_depth:
            raise ValueError("Invalid Newick content: incomplete tree or missing semicolon ';'")

    def read_nexus(self, file_path: str) -> str:
        text = self.read_text(file_path)
        return self.parse_nexus_text(text)

    def read_tree(self, file_path: str) -> str:
        with Path(file_path).open(encoding="utf-8-sig") as stream:
            prefix = stream.read(4096).lstrip()
        if prefix.upper().startswith("#NEXUS"):
            return self.read_nexus(file_path)
        return self.read_newick(file_path)

    def read_tree_collection(self, file_path: str) -> TreeCollection:
        text = self.read_text(file_path)
        stripped = text.lstrip()

        if stripped.upper().startswith("#NEXUS"):
            collection = self.parse_nexus_tree_collection(text)
        else:
            records = (("tree %d" % i, record)
                       for i, record in enumerate(self._iter_newick_records(StringIO(text)), 1))
            collection = self._collection(records, "newick", [], {})
        collection.source_path = str(Path(file_path))
        return collection

    def parse_nexus_text(self, text: str) -> str:
        count = 0
        for statement in self._iter_newick_records(StringIO(text)):
            if self._nexus_command(statement) in ("tree", "utree"):
                count += 1
                if count > 1:
                    raise MultipleTreesError()
        translate_map = self._parse_translate_block(text)
        tree_text = self._parse_tree_block(text)

        if translate_map:
            tree_text = self._replace_numeric_taxa(tree_text, translate_map)

        return tree_text

    def _nexus_command(self, statement):
        depth = 0
        token = []
        for char in statement:
            if depth:
                if char == "[":
                    depth += 1
                elif char == "]":
                    depth -= 1
            elif char == "[":
                if token:
                    break
                depth = 1
            elif char.isspace():
                if token:
                    break
            elif char.isalpha():
                token.append(char)
            else:
                break
        return "".join(token).lower()

    def parse_nexus_tree_collection(self, text: str) -> TreeCollection:
        translate_map = self._parse_translate_block(text)
        taxa_names = self._parse_taxlabels_block(text)
        return self._collection(self._parse_all_tree_blocks(text), "nexus", taxa_names, translate_map)

    def _collection(self, records, format_name, taxa_names, translate_map):
        entries = []
        for tree_name, raw_tree_text in records:
            translated = raw_tree_text
            if translate_map:
                translated = self._replace_numeric_taxa(translated, translate_map)

            parsed_tree = None
            parse_error = ""
            is_bifurcating = False

            try:
                parsed_tree = self._parse_ete_tree(translated)
                is_bifurcating = self._is_fully_bifurcating(parsed_tree)
            except Exception as exc:
                parse_error = str(exc)

            entries.append(
                TreeCollectionEntry(
                    tree_name=tree_name,
                    original_tree_text=raw_tree_text,
                    translated_tree_text=translated,
                    parsed_tree=parsed_tree,
                    is_bifurcating=is_bifurcating,
                    parse_error=parse_error,
                )
            )

        return TreeCollection(
            source_path="",
            format_name=format_name,
            taxa_names=taxa_names,
            translate_map=translate_map,
            entries=entries,
        )

    def _parse_translate_block(self, text: str) -> dict:
        if "translate" not in text.lower():
            return {}
        blocks = [record for record in self._iter_newick_records(StringIO(text))
                  if self._nexus_command(record) == "translate"]
        if len(blocks) > 1:
            raise ValueError("This NEXUS file has multiple taxon translation tables. "
                             "Separate the TREES blocks before importing.")
        if not blocks:
            return {}
        block = blocks[0][self._command_start(blocks[0]) + len("translate"):].strip()[:-1]
        translate_map = {}
        entry = re.compile(r"""\s*(\d+)\s+('(?:[^']|'')*'|"(?:[^"]|"")*"|[^,\s'"]+)\s*(,|$)""")
        pos = 0
        while pos < len(block):
            match = entry.match(block, pos)
            if not match:
                raise ValueError("Unsupported NEXUS Translate entry near: %s" % block[pos:pos + 60].strip())
            key, value = match.group(1, 2)
            if key in translate_map:
                raise ValueError("Duplicate NEXUS Translate key: %s" % key)
            if value[0] in "'\"":
                quote = value[0]
                value = value[1:-1].replace(quote * 2, quote)
            translate_map[key] = value
            pos = match.end()

        return translate_map

    def _parse_taxlabels_block(self, text: str) -> list:
        match = re.search(
            r"Taxlabels\s+(.*?)\s*;",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if not match:
            return []

        block = match.group(1)
        names = []
        for line in block.splitlines():
            s = line.strip()
            if not s:
                continue
            s = s.rstrip(",")
            s = s.strip("'").strip('"')
            if s:
                names.append(s)

        return names

    def _parse_tree_block(self, text: str) -> str:
        return self._parse_all_tree_blocks(text)[0][1]

    @staticmethod
    def _command_start(statement):
        # Leading comments can themselves contain '=' or the word 'tree'.
        depth = 0
        for start, char in enumerate(statement):
            if char == "[":
                depth += 1
            elif depth and char == "]":
                depth -= 1
            elif not depth and not char.isspace():
                break
        return start

    @classmethod
    def _tree_declaration(cls, statement):
        match = re.fullmatch(
            r"""u?tree\s+(?:\*\s*)?('(?:[^']|'')*'|"(?:[^"]|"")*"|[^\s=]+)\s*(?:\[[^\]]*\]\s*)?=\s*(?:\[[^\]]*\]\s*)?(.+;)""",
            statement[cls._command_start(statement):], flags=re.IGNORECASE | re.DOTALL)
        if not match:
            raise ValueError("Cannot read a NEXUS tree declaration.")
        return match.group(1).strip("'\""), match.group(2).strip()

    def _parse_all_tree_blocks(self, text: str) -> list:
        items = [self._tree_declaration(record) for record in self._iter_newick_records(StringIO(text))
                 if self._nexus_command(record) in ("tree", "utree")]

        if not items:
            raise ValueError("No tree definitions were found in the NEXUS tree set.")

        return items

    def _replace_numeric_taxa(self, tree_text: str, translate_map: dict) -> str:
        def repl(match):
            token = match.group(1)
            label = translate_map.get(token, token)
            return label if re.fullmatch(r"[\w.-]+", label) else "'" + label.replace("'", "''") + "'"

        # BEAST can put node annotations between a numeric tip and its branch.
        # Translate the tip token, never numbers inside those annotations.
        pattern = r'(?<=[(,])\s*(\d+)\s*(?=[:),\[]|$)'
        parts = re.split(r'(\[.*?\])', tree_text, flags=re.DOTALL)
        return ''.join(part if i % 2 else re.sub(pattern, repl, part)
                       for i, part in enumerate(parts))

    def _strip_newick_comments(self, tree_text: str) -> str:
        return re.sub(r"\[.*?\]", "", tree_text)

    def _parse_ete_tree(self, tree_text: str):
        if any(char in tree_text for char in ("'", '"', "[")):
            from infrastructure.biogeo_rs.input_settings import parse_engine_tree
            return parse_engine_tree(tree_text)
        from ete3 import Tree
        return Tree(tree_text, format=1)

    def _is_fully_bifurcating(self, tree) -> bool:
        for node in tree.traverse():
            if node.is_leaf():
                continue
            if len(node.children) != 2:
                return False
        return True
