r"""Reuse the original proposal renderer for editable Word maths, tables and images.

Adapter-only changes: numbered equations, image height bounds and inline \( \).
The engine copies remain unchanged.
"""
import importlib.util,re,sys
from pathlib import Path
from docx.enum.text import WD_ALIGN_PARAGRAPH,WD_TAB_ALIGNMENT
from docx.shared import Cm,Inches
from . import core

def load(kind='proposal'):
    path=core.ROOT/'engines/proposal-generator-cn/skills/proposal-generator-cn/tools/md2docx.py'
    spec=importlib.util.spec_from_file_location('tq_proposal_export',path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    if kind=='paper':
        from .authoring_visuals import omml_engine,validate_math
        from lxml import etree
        engine=omml_engine()
        def convert(expr,display):
            validate_math(expr,'paper');return etree.tostring(engine.latex_to_omml(expr,display=display),encoding='unicode')
        mod.unknown_commands=lambda expr:[]
        mod.latex_to_omml_inline=lambda expr:convert(expr,False)
        mod.latex_to_omml_para=lambda expr:convert(expr,True)
    original_extract=mod.extract_equations
    def equations(text):
        parts=original_extract(text)
        for i,(typ,value) in enumerate(parts):
            if typ=='display' and i+1<len(parts) and parts[i+1][0]=='md':
                m=re.match(r'^[ \t]*\(\s*(\d+)\s*\)',parts[i+1][1])
                if m:
                    parts[i]=typ,value+'@@NUMBER:'+m.group(1)
                    parts[i+1]='md',parts[i+1][1][m.end():]
        return parts
    mod.extract_equations=equations
    original_display=mod.Builder.equation_display
    def display(self,expr):
        m=re.search(r'@@NUMBER:(\d+)$',expr);number=m.group(1) if m else None
        expr=expr[:m.start()] if m else expr
        original_display(self,expr)
        if number:
            p=self.doc.paragraphs[-1];p.alignment=WD_ALIGN_PARAGRAPH.LEFT
            section=self.doc.sections[-1];width=section.page_width-section.left_margin-section.right_margin
            p.paragraph_format.tab_stops.add_tab_stop(int(width/2),WD_TAB_ALIGNMENT.CENTER)
            p.paragraph_format.tab_stops.add_tab_stop(width,WD_TAB_ALIGNMENT.RIGHT)
            # Tab before the math element, number after it in the same paragraph.
            run=p.add_run('\t');p._p.remove(run._r);p._p.insert(1,run._r)
            p.add_run('\t('+number+')')
    mod.Builder.equation_display=display
    original_image=mod.Builder.image
    def image(self,alt,rel,next_line):
        before=len(self.doc.inline_shapes);original_image(self,alt,rel,next_line)
        for shape in list(self.doc.inline_shapes)[before:]:
            if shape.height>Cm(18):
                ratio=Cm(18)/shape.height;shape.width=int(shape.width*ratio);shape.height=Cm(18)
        if len(self.doc.inline_shapes)>before and mod.CAPTION_LINE.match((alt or '').strip()) and not mod.CAPTION_LINE.match((next_line or '').strip()):self.caption(alt.strip())
    mod.Builder.image=image
    return mod

def normalize(content):
    content=re.sub(r'\\\((.+?)\\\)',lambda m:'$'+m.group(1)+'$',content,flags=re.S)
    content=re.sub(r'\\\[(.*?)\\\]',lambda m:'$$\n'+m.group(1).strip()+'\n$$',content,flags=re.S)
    return content

def write(source,dest,kind='proposal'):
    mod=load(kind);text=normalize(Path(source).read_text('utf-8-sig'));mod.build(text,str(dest),base_dir=str(Path(source).parent),toc=False)
    if mod.WARNINGS:raise ValueError('图式 Word 严格转换检查未通过：'+str(mod.WARNINGS))
    from docx import Document
    doc=Document(dest)
    for section in doc.sections:section.page_width=Cm(21);section.page_height=Cm(29.7)
    doc.save(dest)

def latex(content):
    """Preserve checked LaTeX maths; all ordinary text remains escaped."""
    from .authoring_visuals import validate_math
    content=normalize(content)
    def esc(s):return ''.join({'\\':r'\textbackslash{}','&':r'\&','%':r'\%','$':r'\$','#':r'\#','_':r'\_','{':r'\{','}':r'\}','~':r'\textasciitilde{}','^':r'\textasciicircum{}'}.get(c,c) for c in s)
    def inline(s):
        parts=[];last=0
        for m in re.finditer(r'(?<!\$)\$(?!\$)([^$\n]+)\$(?!\$)',s):
            validate_math(m.group(1));parts += [esc(s[last:m.start()]),'$'+m.group(1)+'$'];last=m.end()
        parts.append(esc(s[last:]));return ''.join(parts)
    lines=content.splitlines();out=[];i=0
    while i<len(lines):
        line=lines[i].strip();i+=1
        if not line:out.append('');continue
        if line.startswith('$$'):
            block=[line]
            if line=='$$':
                while i<len(lines):
                    block.append(lines[i]);i+=1
                    if re.match(r'^\s*\$\$',block[-1]):break
            m=re.fullmatch(r'\$\$\s*(.*?)\s*\$\$\s*(?:\((\d+)\))?', '\n'.join(block),re.S)
            if not m:raise ValueError('独立公式分隔符不完整')
            expr=m.group(1);validate_math(expr)
            out.append(r'\begin{equation}'+('\n'+expr+'\n')+(r'\tag{'+m.group(2)+'}' if m.group(2) else '')+r'\end{equation}');continue
        image=re.fullmatch(r'!\[([^\]]*)\]\(([^)]+)\)',line)
        if image:
            rel=image.group(2)
            if not re.fullmatch(r'assets/[A-Za-z0-9_.-]+\.(?:png|jpg|jpeg|webp)',rel):raise ValueError('LaTeX 图片须为已复制的安全素材')
            out += [r'\begin{figure}[htbp]\centering',r'\includegraphics[width=0.90\linewidth,height=0.60\textheight,keepaspectratio]{'+rel+'}',r'\par\small '+esc(image.group(1)),r'\end{figure}'];continue
        if line.startswith('#'):
            depth=len(line)-len(line.lstrip('#'));command={1:'section',2:'section',3:'subsection'}.get(depth,'subsubsection');out.append('\\'+command+'*{'+inline(line.lstrip('# '))+'}');continue
        if line.startswith('|'):
            rows=[line]
            while i<len(lines) and lines[i].strip().startswith('|'):rows.append(lines[i].strip());i+=1
            rows=[r for r in rows if not re.fullmatch(r'[| :\-]+',r)];cells=[r.strip('|').split('|') for r in rows];count=max(len(r) for r in cells)
            if count>8:raise ValueError('表格列数超过当前 PDF 排版预算，请拆表')
            out.append(r'\begin{center}\small\begin{tabular}{|'+'|'.join([rf'p{{{0.86/count:.3f}\linewidth}}']*count)+r'|}\hline')
            for row in cells:out.append(' & '.join(inline(x.strip()) for x in row+['']*(count-len(row)))+r'\\\hline')
            out.append(r'\end{tabular}\end{center}');continue
        out.append(inline(re.sub(r'\*\*([^*]+)\*\*',r'\1',line))+'\n')
    return '\\documentclass[UTF8]{ctexart}\n\\usepackage[margin=2.5cm]{geometry}\n\\usepackage{amsmath,amssymb,graphicx}\n\\begin{document}\n'+'\n'.join(out)+'\n\\end{document}\n'

def audit_docx(path,content):
    import zipfile
    from lxml import etree
    with zipfile.ZipFile(path) as z:root=etree.fromstring(z.read('word/document.xml'));media=len([x for x in z.namelist() if x.startswith('word/media/')])
    math_count=len(root.findall('.//{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath'))
    drawings=len(root.findall('.//{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}inline'))
    expected=len(re.findall(r'\$\$.*?\$\$|(?<!\$)\$(?!\$)[^$\n]+\$(?!\$)|\\\(.+?\\\)',content,re.S));images=len(re.findall(r'!\[',content))
    return {'name':'editable_math_and_images','status':'PASS' if math_count>=expected and drawings>=images else 'FAIL','omml_count':math_count,'expected_equations':expected,'embedded_media':media,'drawing_count':drawings,'image_references':images}

if __name__=='__main__':write(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3] if len(sys.argv)>3 else 'proposal')
