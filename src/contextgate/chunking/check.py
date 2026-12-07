from contextgate.chunking.chunker import chunk_pages

doc = (
    "# Visitor Policy\n## Badges\nAll visitors wear a badge.\n\n## Hours\nOpen 9 to 5.\n"
    "# Pharmacy Price List\n## Aspirin\nPrice: 4 dollars.\n# Lonely Title\n"
    + "Long sentence here. " * 120
)
pages = [{"number": 1, "text": doc}, {"number": 2, "text": "Plain page with no headings at all."}]

chunks = chunk_pages(pages)
for c in chunks:
    print(c.index, c.page_number, repr(c.heading), len(c.text))

joined = " ".join(c.text for c in chunks)
for word in ["Visitor Policy", "Badges", "Pharmacy Price List", "Aspirin",
             "Lonely Title", "Plain page", "Open 9 to 5"]:
    assert word in joined, "lost: " + word
print("OK")