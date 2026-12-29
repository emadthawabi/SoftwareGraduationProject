"""Every link between two rows also checks that both belong to the same office.

The normal foreign keys only check that the other row exists. This adds, for each of them, a second
one on (column, office_id), so the database refuses a link to another office even if the code forgets
to check. Row-level security does not cover this: foreign key checks ignore it.
"""
from sqlalchemy import ForeignKeyConstraint, MetaData, UniqueConstraint


def add_same_office_links(metadata: MetaData) -> None:
    links = set()
    for table in metadata.tables.values():
        for column in table.columns:
            for key in column.foreign_keys:
                parent = key.column.table
                if key.column.name == "id" and "office_id" in parent.c and "office_id" in table.c:
                    links.add((table, column.name, parent))
    for parent in {parent for _, _, parent in links}:
        parent.append_constraint(UniqueConstraint("id", "office_id"))  # what the new keys point at
    for table, column, parent in sorted(links, key=lambda link: (link[0].name, link[1])):
        table.append_constraint(ForeignKeyConstraint(
            [column, "office_id"], [f"{parent.name}.id", f"{parent.name}.office_id"]))
