from backend.app.models.memory import MemoryEntry, MemorySection, MemoryDoc


class MemoryOperations:

    @staticmethod
    def aggregate_to_section(memory_entries: list[MemoryEntry]) -> MemorySection:
        """
        Aggregates a list of MemoryEntry objects into a single MemorySection.
        """
        if not memory_entries:
            raise ValueError("The list of memory entries is empty.")

        section_id = memory_entries[0].section
        return MemorySection(
            id=section_id,
            section=section_id,
            entries=memory_entries
        )

    @staticmethod
    def aggregate_to_doc(memory_sections: list[MemorySection]) -> MemoryDoc:
        """
        Aggregates a list of MemorySection objects into a single MemoryDoc.
        """
        if not memory_sections:
            raise ValueError("The list of memory sections is empty.")

        doc_id = memory_sections[0].id
        return MemoryDoc(
            id=doc_id,
            sections=memory_sections
        )

    @staticmethod
    def convert_to_markdown(entry: MemoryEntry | MemorySection | MemoryDoc) -> str:
        """
        Converts a memory object to a markdown string.

        One strategy per type; the containers call this method on their children,
        so each branch only renders its own level:
            MemoryEntry   -> "- [id] content"            (id shown because forget() needs it)
            MemorySection -> "## section" + its entries, in order_num order
            MemoryDoc     -> its non-empty sections, separated by blank lines
        """
        if isinstance(entry, MemoryEntry):
            return f"- [{entry.id}] {entry.content}"

        if isinstance(entry, MemorySection):
            entries = sorted(entry.entries, key=lambda e: e.order_num)
            lines = [f"## {entry.section}"]
            lines += [MemoryOperations.convert_to_markdown(e) for e in entries]
            return "\n".join(lines)

        if isinstance(entry, MemoryDoc):
            sections = [s for s in entry.sections if s.entries]  # skip empty sections
            if not sections:
                return "No memory notes yet."
            return "\n\n".join(MemoryOperations.convert_to_markdown(s) for s in sections)

        raise TypeError(f"No markdown converter for {type(entry).__name__}")
