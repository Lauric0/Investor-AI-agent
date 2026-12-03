import pdfplumber

with pdfplumber.open("etats_financiers.pdf") as pdf:
    print("Nombre de pages :", len(pdf.pages))
    for i, page in enumerate(pdf.pages[:5], 1):
        print(i, repr((page.extract_text() or "")[:200]))
