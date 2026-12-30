"""Remove direct contact fields from the version committed to a public repository."""
import csv
import json
import re
from pathlib import Path

def build():
    root = Path("solufugl/data")
    with (root/"island.csv").open(encoding="utf-8-sig", newline="") as source, (root/"fyrirtaeki.csv").open("w",encoding="utf-8-sig",newline="") as out:
        reader=csv.DictReader(source)
        writer=csv.DictWriter(out,reader.fieldnames,lineterminator="\n")
        writer.writeheader()
        for row in reader:
            for key in ("address","phone","email"):
                row[key]=""
            if re.search(r"@|\b\d{3}[- ]?\d{4}\b",row["name"]):
                row["name"]=re.sub(r"\b\d{3}[- ]?\d{4}\b|[\w.+-]+@[\w.-]+","",row["name"]).strip()
            if re.search(r"@|%40|/[\w.-]*\d{6}-?\d{4}\b",row["site"],re.I):
                row["site"]=""
            writer.writerow(row)
    print("Wrote public catalogue without phone numbers, email or street addresses.")


if __name__=="__main__":
    build()

