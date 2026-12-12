
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

# TODO: Keep this for now - more optimal to change to character limit on overall memory doc but smth vital rn.
# TODO: Put this into centralised config file 
MAX_MEMORIES = 100

# Suggested headings, shown in the prompt so the agent reuses them instead of
# inventing near-duplicates ("Equipment" next to "Kitchen & equipment").
SEED_SECTIONS = ["Tastes", "Kitchen & equipment", "Household", "Formatting", "Past recipes"]

class MemoryEntry(BaseModel):
    """
    """
    id: str
    order_num: int
    section: str
    content: str
    created_at: datetime
    last_updated: datetime
    source: Literal["agent", "user"]  
    
class MemorySection(BaseModel):
    """
    """
    id: str
    section: str
    entries: list[MemoryEntry]

class MemoryDoc(BaseModel): 
    """
    """
    id: str
    sections: list[MemorySection]
