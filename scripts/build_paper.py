from pathlib import Path
import re
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

src=Path('docs/IEEE_RESEARCH_PAPER.md').read_text(encoding='utf-8').splitlines()
doc=Document()
sec=doc.sections[0]
sec.page_width=Inches(8.5);sec.page_height=Inches(11)
sec.top_margin=Inches(.62);sec.bottom_margin=Inches(.62);sec.left_margin=Inches(.68);sec.right_margin=Inches(.68)
styles=doc.styles
for name in ['Normal','Body Text']:
 st=styles[name];st.font.name='Times New Roman';st.font.size=Pt(9);st.font.color.rgb=RGBColor(0,0,0)
 st.paragraph_format.space_after=Pt(3);st.paragraph_format.line_spacing=1.0
for name,size in [('Heading 1',10),('Heading 2',9.5),('Heading 3',9)]:
 st=styles[name];st.font.name='Times New Roman';st.font.size=Pt(size);st.font.bold=True;st.font.color.rgb=RGBColor(0,0,0);st.paragraph_format.space_before=Pt(7);st.paragraph_format.space_after=Pt(3);st.paragraph_format.keep_with_next=True

def fmt(p,text,bold=False,italic=False,size=None):
 r=p.add_run(text);r.bold=bold;r.italic=italic;r.font.name='Times New Roman';r.font.color.rgb=RGBColor(0,0,0)
 if size:r.font.size=Pt(size)
 return r

def add_plain(text, style='Normal',center=False):
 p=doc.add_paragraph(style=style)
 if center:p.alignment=WD_ALIGN_PARAGRAPH.CENTER
 # lightweight inline markdown support
 chunks=re.split(r'(\*\*.*?\*\*|\*.*?\*)',text)
 for c in chunks:
  if c.startswith('**') and c.endswith('**'):fmt(p,c[2:-2],bold=True)
  elif c.startswith('*') and c.endswith('*'):fmt(p,c[1:-1],italic=True)
  else:fmt(p,c)
 return p

# Full-width IEEE title and abstract block.
title=src[0].lstrip('# ').strip()
p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_after=Pt(7)
fmt(p,title,bold=True,size=18)
p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_after=Pt(3)
fmt(p,'CSET 346 — Natural Language Processing',bold=True,size=10)
p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_after=Pt(9)
fmt(p,'Research prototype paper · empirical evaluation pending human data collection',italic=True,size=8.5)

abstract='';keywords='';body_start=0
for i,line in enumerate(src):
 if line.startswith('## Abstract'):
  j=i+1;arr=[]
  while j<len(src) and not src[j].startswith('**Index Terms'):
   if src[j].strip():arr.append(src[j].strip())
   j+=1
  abstract=' '.join(arr)
  if j<len(src):keywords=src[j].replace('**Index Terms—**','').strip()
  body_start=j+1;break
p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY;p.paragraph_format.space_after=Pt(3)
fmt(p,'Abstract—',bold=True);fmt(p,abstract)
p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY;p.paragraph_format.space_after=Pt(8)
fmt(p,'Index Terms—',bold=True);fmt(p,keywords,italic=True)

# Continue the same page in IEEE two-column body.
bodysec=doc.add_section(WD_SECTION.CONTINUOUS)
bodysec.page_width=Inches(8.5);bodysec.page_height=Inches(11)
bodysec.top_margin=Inches(.62);bodysec.bottom_margin=Inches(.62);bodysec.left_margin=Inches(.68);bodysec.right_margin=Inches(.68)
cols=bodysec._sectPr.xpath('./w:cols')
if cols:
 cols[0].set(qn('w:num'),'2');cols[0].set(qn('w:space'),'360');cols[0].set(qn('w:equalWidth'),'1')
else:
 e=OxmlElement('w:cols');e.set(qn('w:num'),'2');e.set(qn('w:space'),'360');bodysec._sectPr.append(e)

paragraph=[]
def flush():
 global paragraph
 if paragraph:
  add_plain(' '.join(paragraph)).alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
  paragraph=[]
for line in src[body_start:]:
 s=line.strip()
 if not s:flush();continue
 if s.startswith('#'):
  flush();level=len(s)-len(s.lstrip('#'));text=s[level:].strip()
  add_plain(text,style='Heading 1' if level<=2 else 'Heading 2')
 elif s.startswith('```'):flush()
 elif s.startswith('[') and s.startswith('[1]') or s.startswith('[2]') or s.startswith('[3]') or s.startswith('[4]') or s.startswith('[5]'):
  flush();p=add_plain(s);p.paragraph_format.left_indent=Inches(.12);p.paragraph_format.first_line_indent=Inches(-.12)
  for r in p.runs:r.font.size=Pt(8)
 elif s.startswith('- '):
  flush();p=doc.add_paragraph(style='Normal');p.paragraph_format.left_indent=Inches(.15);p.paragraph_format.first_line_indent=Inches(-.12);fmt(p,'• '+s[2:])
 else:paragraph.append(s)
flush()
# Header/footer on the body section.
header=bodysec.header.paragraphs[0];header.alignment=WD_ALIGN_PARAGRAPH.RIGHT
fmt(header,'NYAYALENS  |  CSET 346',size=7)
footer=bodysec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
fmt(footer,'Research prototype · not legal advice · ',size=7)
f=OxmlElement('w:fldSimple');f.set(qn('w:instr'),'PAGE');footer._p.append(f)
for section in doc.sections:
 section.different_first_page_header_footer=False

doc.core_properties.title=title
doc.core_properties.subject='IEEE-style research prototype paper; all empirical results pending real human gold data.'
doc.core_properties.author='NyayaLens project team'
out=Path('docs/IEEE_RESEARCH_PAPER.docx');doc.save(out);print(out, out.stat().st_size)
