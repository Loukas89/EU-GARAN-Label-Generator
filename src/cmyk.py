"""Vector-only DeviceCMYK output for the pinned monochrome GARAN template."""
from pathlib import Path
from tempfile import TemporaryDirectory

from print_checks import verify_pdf

# Cairo serializes these template inks as RGB. Never approximate unknown colours.
BLACK = {(0, 0, 0), (1, 1, 1), (35, 31, 32)}
WHITE = (255, 255, 255)
UNSUPPORTED = {"cs", "CS", "sc", "SC", "scn", "SCN", "sh", "BI", "INLINE IMAGE"}
CMYK = {(0, 0, 0, 0), (0, 0, 0, 1)}


def _separation(values):
    rgb = tuple(round(float(v) * 255) for v in values)
    if rgb == WHITE:
        return 0
    if rgb in BLACK:
        return 1
    raise ValueError(f"Unrecognized monochrome template ink {rgb}")


def _process(pdf, convert):
    import pikepdf as pk

    if len(pdf.pages) != 1:
        raise ValueError("Expected one GARAN page")
    pending = [pdf.pages[0].obj]
    visited = set()
    observed = set()
    while pending:
        node = pending.pop()
        if node.objgen in visited:
            continue
        visited.add(node.objgen)
        resources = node.get("/Resources", {})
        if any(key in resources for key in ("/ColorSpace", "/Pattern", "/Shading")):
            raise ValueError("Unsupported colour resources")
        for state in resources.get("/ExtGState", {}).values():
            if (set(state.keys()) - {"/CA", "/ca", "/Type", "/BM", "/SMask"}
                    or str(state.get("/BM", "/Normal")) != "/Normal"
                    or str(state.get("/SMask", "/None")) != "/None"
                    or any(state.get(key, 1) != 1 for key in ("/CA", "/ca"))):
                raise ValueError("Unexpected graphics state")
        for obj in resources.get("/XObject", {}).values():
            if obj.get("/Subtype") != pk.Name.Form:
                raise ValueError("Expected only vector forms")
            pending.append(obj)
        group = node.get("/Group")
        if group is not None and "/CS" in group:
            if convert and group.CS in (pk.Name.DeviceRGB, pk.Name.DeviceGray):
                group.CS = pk.Name.DeviceCMYK
            if group.CS != pk.Name.DeviceCMYK:
                raise ValueError("Non-CMYK transparency group")

        rewritten = []
        for instruction in pk.parse_content_stream(node):
            op = str(instruction.operator)
            if op in UNSUPPORTED:
                raise ValueError(f"Unsupported PDF operator {op}")
            if op in {"rg", "RG", "g", "G"}:
                if not convert:
                    raise ValueError("Residual RGB or gray ink")
                values = list(instruction.operands)
                ink = _separation(values * 3 if len(values) == 1 else values)
                instruction = pk.ContentStreamInstruction(
                    [0, 0, 0, ink], pk.Operator("K" if op.isupper() else "k")
                )
            elif op in {"k", "K"}:
                colour = tuple(instruction.operands)
                if colour not in CMYK:
                    raise ValueError("Unexpected process ink")
                observed.add(colour)
            rewritten.append(instruction)

        if convert:
            stream = pk.unparse_content_stream(rewritten)
            if node.get("/Type") == pk.Name.Page:
                node.Contents = pdf.make_stream(stream)
            else:
                node.write(stream)
    if not convert and observed != CMYK:
        raise ValueError("Expected paper white and pure process black")


def export_cmyk(proof: Path, *, aligned=False) -> Path:
    """Publish only after reopening and validating the converted document."""
    import pikepdf as pk

    target = proof.with_name(proof.stem + "_CMYK.pdf")
    with TemporaryDirectory(dir=proof.parent) as tmp:
        staged = Path(tmp) / target.name
        with pk.open(proof) as pdf:
            _process(pdf, convert=True)
            pdf.save(staged)
        with pk.open(staged) as pdf:
            _process(pdf, convert=False)
        verify_pdf(staged, aligned=aligned)
        staged.replace(target)
    return target
