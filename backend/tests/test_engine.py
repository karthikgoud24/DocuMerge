import io

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter

from documerge.domain.states import JobState, transition
from documerge.engine.drive import extract_drive_id
from documerge.engine.processing import merge_pdf, to_pdf, validate


def pdf_bytes():
    w=PdfWriter(); w.add_blank_page(width=612,height=792); b=io.BytesIO(); w.write(b); return b.getvalue()

def test_pdf_validate_and_merge(tmp_path):
    a=pdf_bytes(); assert validate(a,"a.pdf",100000) == ".pdf"
    out=tmp_path/"out.pdf"
    assert merge_pdf([a,a],out,10)==2
    assert len(PdfReader(out).pages)==2

def test_image_conversion():
    b=io.BytesIO()
    Image.new("RGB",(20,30),"white").save(b,format="PNG")
    raw=b.getvalue()
    assert validate(raw,"a.png",100000)==".png"
    assert len(PdfReader(io.BytesIO(to_pdf(raw,".png",__import__("pathlib").Path(".")))).pages)==1

def test_magic_mismatch():
    with pytest.raises(ValueError): validate(b"not pdf","bad.pdf",1000)

def test_drive_ids():
    assert extract_drive_id("https://drive.google.com/file/d/abcdefghijk/view")=="abcdefghijk"
    assert extract_drive_id("https://docs.google.com/document/d/abcdefghijk/edit")=="abcdefghijk"
    with pytest.raises(ValueError): extract_drive_id("https://evil.example/file/d/abcdefghijk")

def test_state_machine():
    assert transition(JobState.CREATED,JobState.VALIDATING)==JobState.VALIDATING
    with pytest.raises(ValueError): transition(JobState.COMPLETED,JobState.MERGING)
