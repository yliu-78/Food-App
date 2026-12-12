from backend.app.models.memory import MemoryEntry, MemorySection, MemoryDoc


class MemoryOperations:

    @staticmethod
    def aggregate_to_section(memory_entries: list[MemoryEntry], section_id: str) -> MemorySection:
        """
        Aggregates a list of MemoryEntry objects into a single MemorySection.
        """
        if not memory_entries:
            raise ValueError("The list of memory entries is empty.")

        subset_memories = [entry for entry in memory_entries if entry.section == section_id]
        return MemorySection(
            id=section_id,
            section=section_id,
            entries=subset_memories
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
    def build_memory_doc(memory_entries: list[MemoryEntry], doc_id: str) -> MemoryDoc:
        """
        Groups a flat list of MemoryEntry objects (as read from Firestore) by section
        and wraps the resulting MemorySections in one MemoryDoc.

        - Sections appear in the order their first entry appears in the list.
        - A section with a single entry becomes a MemorySection holding just that entry.
        - No entries gives an empty MemoryDoc (a new user has no notes yet; not an error).

        doc_id: pass the uid, since there is one memory doc per user.
        """
        # dict keeps insertion order, so this lists each section name once, in first-seen order
        section_ids = list(dict.fromkeys(entry.section for entry in memory_entries))
        sections = [
            MemoryOperations.aggregate_to_section(memory_entries, section_id)
            for section_id in section_ids
        ]
        return MemoryDoc(id=doc_id, sections=sections)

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
