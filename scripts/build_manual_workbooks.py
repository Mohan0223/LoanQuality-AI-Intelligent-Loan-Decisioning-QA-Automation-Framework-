"""Validate canonical manual QA CSVs and explicitly rebuild editable Excel workbooks."""

import argparse
import csv
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "documentation/testing/manual"
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
STATUSES = {"NOT_RUN", "PASS", "FAIL", "BLOCKED", "NOT_APPLICABLE"}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = reader.fieldnames
    if not fields or any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Malformed CSV: {path.name}")
    for row in rows:
        for value in row.values():
            if len(value) > 32767 or value.lstrip().startswith(("=", "+", "-", "@")):
                raise ValueError(f"Unsafe spreadsheet value in {path.name}")
    return fields, rows


def validate():
    tables = {
        name: read_csv(DATA / f"{name}.csv")
        for name in ("test-cases", "defects", "execution-log", "defect-history", "charters")
    }
    _, cases = tables["test-cases"]
    case_ids = [row["Test Case ID"] for row in cases]
    if len(case_ids) != len(set(case_ids)):
        raise ValueError("Duplicate case ID")
    _, requirements = read_csv(ROOT / "documentation/rtm/requirements-traceability.csv")
    req_ids = {row["RequirementID"] for row in requirements}
    covered = set()
    for row in cases:
        requirements_for_case = set(row["Requirement ID"].split(";"))
        if not requirements_for_case <= req_ids:
            raise ValueError("Unknown requirement")
        covered.update(requirements_for_case)
        if row["Status"] not in STATUSES:
            raise ValueError("Invalid case status")
        if row["Status"] == "NOT_RUN" and any(
            row[key] for key in ("Actual Result", "Execution Date", "Evidence Reference")
        ):
            raise ValueError("Unexecuted case contains execution evidence")
        if row["Status"] in {"PASS", "FAIL"} and not all(
            row[key] for key in ("Actual Result", "Execution Date", "Evidence Reference")
        ):
            raise ValueError("Executed case lacks evidence")
        if not all(
            row[key] for key in ("Preconditions", "Test Data", "Test Steps", "Expected Result")
        ):
            raise ValueError("Case design is incomplete")
    if covered != req_ids:
        raise ValueError("Requirement planning coverage is incomplete")
    for requirement in requirements:
        if not set(requirement["ManualTestCaseIDs"].split(";")) <= set(case_ids):
            raise ValueError("RTM refers to an undefined manual case")
    _, defects = tables["defects"]
    defect_ids = {row["Bug ID"] for row in defects}
    if len(defect_ids) != len(defects):
        raise ValueError("Duplicate defect ID")
    for row in cases:
        if row["Defect Reference"] and row["Defect Reference"] not in defect_ids:
            raise ValueError("Unknown defect reference")
    for row in tables["defect-history"][1]:
        if row["Bug ID"] not in defect_ids:
            raise ValueError("Unknown defect in history")
    for row in tables["execution-log"][1]:
        if row["Test Case ID"] not in case_ids:
            raise ValueError("Unknown execution case")
        if not all(
            row[key]
            for key in (
                "Executor",
                "Execution Date",
                "Actual Result",
                "Evidence Reference",
                "Build version",
                "Environment",
                "Browser",
            )
        ):
            raise ValueError("Incomplete execution log")
        if row["Execution Mode"] != "HUMAN_MANUAL" or row["Status"] not in STATUSES - {"NOT_RUN"}:
            raise ValueError("Human execution log contains an invalid mode/status")
    for row in cases:
        if row["Status"] in {"PASS", "FAIL"} and not any(
            execution["Test Case ID"] == row["Test Case ID"]
            and execution["Status"] == row["Status"]
            and execution["Evidence Reference"] == row["Evidence Reference"]
            and execution["Execution Date"] == row["Execution Date"]
            for execution in tables["execution-log"][1]
        ):
            raise ValueError("Case result has no matching human execution record")
        if row["Status"] == "FAIL" and not row["Defect Reference"]:
            raise ValueError("Failed case has no defect reference")
    return tables


def column(index):
    value = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        value = chr(65 + remainder) + value
    return value


def xml(element):
    return ET.tostring(element, encoding="utf-8", xml_declaration=True)


def sheet(fields, rows):
    root = ET.Element("worksheet", xmlns=NS)
    views = ET.SubElement(root, "sheetViews")
    view = ET.SubElement(views, "sheetView", workbookViewId="0")
    ET.SubElement(
        view, "pane", ySplit="1", topLeftCell="A2", activePane="bottomLeft", state="frozen"
    )
    cols = ET.SubElement(root, "cols")
    for index, field in enumerate(fields, 1):
        width = (
            58
            if field
            in {"Test Steps", "Expected Result", "Actual Result", "Description", "Comments"}
            else 26
        )
        ET.SubElement(
            cols, "col", min=str(index), max=str(index), width=str(width), customWidth="1"
        )
    data = ET.SubElement(root, "sheetData")
    for number, values in enumerate([fields] + [[row[key] for key in fields] for row in rows], 1):
        row = ET.SubElement(
            data, "row", r=str(number), ht="90" if number > 1 else "32", customHeight="1"
        )
        for index, value in enumerate(values, 1):
            cell = ET.SubElement(
                row, "c", r=f"{column(index)}{number}", t="inlineStr", s="1" if number == 1 else "2"
            )
            inline = ET.SubElement(cell, "is")
            text = ET.SubElement(
                inline, "t", {"{http://www.w3.org/XML/1998/namespace}space": "preserve"}
            )
            text.text = value
    ET.SubElement(root, "autoFilter", ref=f"A1:{column(len(fields))}{max(1, len(rows) + 1)}")
    validations = {}
    if "Status" in fields:
        validations["Status"] = "NOT_RUN,PASS,FAIL,BLOCKED,NOT_APPLICABLE"
    if "Priority" in fields:
        validations["Priority"] = "P0,P1,P2,P3"
    if "Defect status" in fields:
        validations["Defect status"] = (
            "NEW,ASSIGNED,IN_PROGRESS,FIXED,READY_FOR_RETEST,VERIFIED,CLOSED,REOPENED,DEFERRED,DUPLICATE,REJECTED"
        )
    if validations:
        container = ET.SubElement(root, "dataValidations", count=str(len(validations)))
        for field, values in validations.items():
            letter = column(fields.index(field) + 1)
            item = ET.SubElement(
                container,
                "dataValidation",
                type="list",
                allowBlank="1",
                showErrorMessage="1",
                errorTitle="Choose a supported value",
                error="Use the dropdown list.",
                sqref=f"{letter}2:{letter}1048576",
            )
            ET.SubElement(item, "formula1").text = f'"{values}"'
    return xml(root)


def workbook(path, sheets):
    rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    office_rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    types = ET.Element(
        "Types", xmlns="http://schemas.openxmlformats.org/package/2006/content-types"
    )
    for extension, content in (
        ("rels", "application/vnd.openxmlformats-package.relationships+xml"),
        ("xml", "application/xml"),
    ):
        ET.SubElement(types, "Default", Extension=extension, ContentType=content)
    for part, content in (
        (
            "/xl/workbook.xml",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
        ),
        (
            "/xl/styles.xml",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml",
        ),
    ):
        ET.SubElement(types, "Override", PartName=part, ContentType=content)
    book = ET.Element("workbook", xmlns=NS, attrib={"xmlns:r": office_rel})
    book_sheets = ET.SubElement(book, "sheets")
    relationships = ET.Element("Relationships", xmlns=rel_ns)
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        for index, (name, fields, rows) in enumerate(sheets, 1):
            ET.SubElement(
                book_sheets, "sheet", name=name, sheetId=str(index), attrib={"r:id": f"rId{index}"}
            )
            ET.SubElement(
                relationships,
                "Relationship",
                Id=f"rId{index}",
                Type=office_rel + "/worksheet",
                Target=f"worksheets/sheet{index}.xml",
            )
            ET.SubElement(
                types,
                "Override",
                PartName=f"/xl/worksheets/sheet{index}.xml",
                ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
            )
            archive.writestr(f"xl/worksheets/sheet{index}.xml", sheet(fields, rows))
        ET.SubElement(
            relationships,
            "Relationship",
            Id="styles",
            Type=office_rel + "/styles",
            Target="styles.xml",
        )
        roots = ET.Element("Relationships", xmlns=rel_ns)
        ET.SubElement(
            roots,
            "Relationship",
            Id="rId1",
            Type=office_rel + "/officeDocument",
            Target="xl/workbook.xml",
        )
        styles = f'''<styleSheet xmlns="{NS}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF243763"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="3"><xf/><xf fontId="1" fillId="2" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf><xf fontId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'''  # noqa: E501
        archive.writestr("_rels/.rels", xml(roots))
        archive.writestr("[Content_Types].xml", xml(types))
        archive.writestr("xl/workbook.xml", xml(book))
        archive.writestr("xl/_rels/workbook.xml.rels", xml(relationships))
        archive.writestr("xl/styles.xml", styles)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Overwrite derived XLSX files; preserve edited copies first",
    )
    args = parser.parse_args()
    tables = validate()
    if args.write:
        workbook(
            DATA / "manual-test-cases.xlsx",
            [
                ("Test cases", *tables["test-cases"]),
                ("Human execution log", *tables["execution-log"]),
                ("Exploration charters", *tables["charters"]),
            ],
        )
        workbook(
            DATA / "defect-register.xlsx",
            [
                ("Actual defects", *tables["defects"]),
                ("Lifecycle history", *tables["defect-history"]),
            ],
        )
        fields, rows = read_csv(ROOT / "documentation/rtm/requirements-traceability.csv")
        workbook(DATA / "requirements-traceability.xlsx", [("Requirements", fields, rows)])
    for filename in (
        "manual-test-cases.xlsx",
        "defect-register.xlsx",
        "requirements-traceability.xlsx",
    ):
        with ZipFile(DATA / filename) as archive:
            if archive.testzip() is not None:
                raise ValueError("Damaged workbook archive")
            for name in archive.namelist():
                element = ET.fromstring(archive.read(name))
                if element.findall(f".//{{{NS}}}f"):
                    raise ValueError("Unexpected spreadsheet formula")
    print(
        f"Validated {len(tables['test-cases'][1])} cases, "
        f"{len(tables['defects'][1])} actual defect(s); workbook ZIP/XML checks passed."
    )


if __name__ == "__main__":
    main()
