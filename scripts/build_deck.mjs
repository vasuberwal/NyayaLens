import fs from 'node:fs/promises';
import { Presentation, PresentationFile } from '@oai/artifact-tool';
const W=1280,H=720, C={ink:'#193138',green:'#176B55',forest:'#163B35',mint:'#E4F0EA',paper:'#F5F8F6',white:'#FFFFFF',muted:'#66797B',line:'#D9E2DE',gold:'#D49A45',red:'#9C5145',pale:'#F9EFD9'};
const ppt=Presentation.create({slideSize:{width:W,height:H}});
function text(slide,txt,x,y,w,h,{size='19pt',color=C.ink,bold=false,align='left',valign='top',typeface='Arial',italic=false}={}){
 const s=slide.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{style:'solid',fill:'none',width:0}});s.text=txt;s.text.style={fontSize:size,color,bold,italic,alignment:align,verticalAlignment:valign,wrap:'square',autoFit:'shrinkText',insets:{top:2,right:2,bottom:2,left:2},typeface};return s;
}
function rect(slide,x,y,w,h,fill,{stroke='none',radius=false}={}){return slide.shapes.add({geometry:radius?'roundRect':'rect',position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:stroke,width:stroke==='none'?0:1}})}
function line(slide,x,y,w,h,fill=C.line){rect(slide,x,y,w,h,fill)}
function base(title,eyebrow='NYAYALENS · RESEARCH PROTOTYPE'){
 const s=ppt.slides.add();s.background.fill=C.paper;text(s,eyebrow,58,24,680,24,{size:'10pt',color:C.green,bold:true});text(s,title,58,55,1160,63,{size:'32pt',bold:true});line(s,58,126,1164,2,C.line);text(s,'CSET 346  ·  Not legal advice  ·  Empirical results pending real human data',58,681,900,22,{size:'9pt',color:C.muted});text(s,String(ppt.slides.items.length).padStart(2,'0'),1170,678,50,22,{size:'10pt',color:C.green,bold:true,align:'right'});return s;
}
function notes(s,t){s.speakerNotes.text=t;s.speakerNotes.setVisible(true)}
// 1. Title
{
 const s=ppt.slides.add();s.background.fill=C.forest;rect(s,0,0,16,H,C.gold);text(s,'CSET 346  /  NATURAL LANGUAGE PROCESSING',72,66,800,28,{size:'11pt',color:'#B7D2C5',bold:true});text(s,'NyayaLens',72,150,980,80,{size:'52pt',color:C.white,bold:true});text(s,'Explainable Multilingual Legal Meaning Preservation',76,248,1030,65,{size:'27pt',color:'#D8E8E0'});text(s,'English + Hindi  ·  Indian legal text  ·  Human-in-the-loop research',76,332,980,34,{size:'17pt',color:'#B7CFC4'});line(s,76,410,1128,1,'#49665C');text(s,'Research prototype — no human-gold results are available yet.',76,442,1000,34,{size:'17pt',color:C.pale,bold:true});text(s,'NOT LEGAL ADVICE',76,634,420,25,{size:'10pt',color:'#B7CFC4',bold:true});notes(s,'Introduce the assessment question. NyayaLens is a workbench and research prototype. The study has not yet collected the target human-rated dataset, so do not present performance claims.');
}
// 2. Problem
{
 const s=base('Small wording edits can change legal force');
 text(s,'ILLUSTRATIVE CLAUSE · SYNTHETIC EXAMPLE',70,160,460,26,{size:'10pt',color:C.muted,bold:true});
 text(s,'The tenant shall pay within 30 days.',70,202,495,88,{size:'25pt',bold:true});
 text(s,'The tenant may pay within 60 days.',710,202,495,88,{size:'25pt',bold:true});
 line(s,640,183,2,147,C.line);text(s,'→',590,235,80,50,{size:'27pt',color:C.green,bold:true,align:'center'});
 rect(s,70,342,500,82,C.mint,{radius:true});text(s,'DUTY  →  PERMISSION',91,354,450,28,{size:'17pt',color:C.green,bold:true});text(s,'30 days  →  60 days',91,385,450,25,{size:'14pt',color:C.ink});
 rect(s,710,342,500,82,C.pale,{radius:true});text(s,'LEGAL ELEMENTS TO REVIEW',732,354,450,28,{size:'15pt',color:'#75531D',bold:true});text(s,'Obligation, deadline, and context',732,385,450,25,{size:'14pt',color:C.ink});
 text(s,'Lexical overlap can remain high while the stated rule changes.',70,490,1100,54,{size:'24pt',color:C.ink,bold:true});notes(s,'These clauses are synthetic illustrative text, not quoted legal material. Explain that a small lexical edit can reverse obligation and alter a deadline. This is why a generic similarity score is not enough.');
}
// 3. Scope / research gap
{
 const s=base('Research scope and extension');
 text(s,'REFERENCE SETTING',74,165,400,27,{size:'11pt',color:C.green,bold:true});text(s,'FrJUDGE / JUDGEBERT',74,206,480,40,{size:'22pt',bold:true});text(s,'297 French insurance sentence pairs\nFive annotators · LMP scale 1–10\nLMP agreement reported as α = 0.10 [1]',74,262,475,132,{size:'17pt'});
 line(s,620,170,2,245,C.line);text(s,'NYAYALENS TARGET',704,165,430,27,{size:'11pt',color:C.green,bold:true});text(s,'English + Hindi · Indian law',704,206,490,40,{size:'22pt',bold:true});text(s,'Contracts and consumer protection\nTarget ≥300 real human-rated pairs\nGrouped domain-held-out evaluation',704,262,475,132,{size:'17pt'});
 rect(s,74,458,1125,100,C.forest,{radius:true});text(s,'Research question',96,474,250,26,{size:'12pt',color:'#C3D9CD',bold:true});text(s,'Does a legal-specific cross-encoder better match human LMP judgments than generic similarity?',96,508,1060,34,{size:'20pt',color:C.white,bold:true});text(s,'Source: Beauchemin et al., EMNLP 2025 [1]',74,602,770,20,{size:'10pt',color:C.muted});notes(s,'The reference paper studies 297 French legal sentence simplifications and five annotators. It reports LMP Krippendorff alpha 0.10, so disagreement is material. Our target is English/Hindi Indian law and a different dataset. Citation: Beauchemin et al., 2025, https://aclanthology.org/2025.emnlp-main.5/');
}
// 4. Architecture
{
 const s=base('System architecture');
 const items=[['01','Research workbench','Compare · annotate · inspect'],['02','FastAPI + RBAC','JWT · validation · audit'],['03','SQLAlchemy','Alembic migrations'],['04','PostgreSQL + pgvector','Text · labels · vectors'],['05','ML CLI','Grouped splits · evaluation']];
 const y=175;items.forEach((it,i)=>{const x=64+i*238;rect(s,x,y,205,180,i===4?C.forest:C.white,{stroke:C.line,radius:true});text(s,it[0],x+16,y+16,40,24,{size:'10pt',color:C.green,bold:true});text(s,it[1],x+16,y+55,175,55,{size:'17pt',color:i===4?C.white:C.ink,bold:true});text(s,it[2],x+16,y+121,172,40,{size:'12pt',color:i===4?'#C7DAD0':C.muted});if(i<4)text(s,'→',x+207,y+72,30,32,{size:'22pt',color:C.green,bold:true,align:'center'})});
 text(s,'Source text and provenance remain relational records; vectors are supporting retrieval only.',68,425,1110,40,{size:'20pt',bold:true});text(s,'Docker Compose targets PostgreSQL 16 + pgvector. Local SQLite is for isolated dev/tests.',68,483,1110,30,{size:'15pt',color:C.muted});text(s,'See editable architecture and schema diagrams in docs/diagrams/',68,566,1110,28,{size:'12pt',color:C.green,bold:true});notes(s,'Walk through browser to API to relational database. The ML CLI uses immutable grouped split manifests. pgvector does not replace source text or provide legal proof.');
}
// 5. Data status
{
 const s=base('Data integrity starts with distinct states');
 const states=[['CANDIDATE','Awaiting real human ratings',C.pale,'0 human-gold pairs currently'],['HUMAN ANNOTATED','Independent ratings submitted',C.mint,'One rating per annotator account'],['ADJUDICATED GOLD','Researcher resolves after ≥2 ratings',C.forest,'Counts toward the 300-pair study target']];
 states.forEach((a,i)=>{const x=78+i*400;rect(s,x,180,340,165,a[2],{radius:true});text(s,a[0],x+20,201,295,26,{size:'13pt',color:i===2?C.white:C.green,bold:true});text(s,a[1],x+20,241,295,50,{size:'15pt',color:i===2?C.white:C.ink,bold:true});text(s,a[3],x+20,303,295,25,{size:'11pt',color:i===2?'#C7DAD0':C.muted});if(i<2)text(s,'→',x+346,242,45,38,{size:'23pt',color:C.green,bold:true,align:'center'})});
 text(s,'300',82,416,220,92,{size:'54pt',color:C.green,bold:true});text(s,'target human-adjudicated pairs',280,438,700,36,{size:'21pt',bold:true});text(s,'Minimum balance: 150 English + 150 Hindi; both domains represented in each language.',82,523,1090,34,{size:'16pt'});text(s,'Fixtures and machine-drafted candidates do not count.',82,578,1000,28,{size:'13pt',color:C.red,bold:true});notes(s,'State the current count honestly: zero genuine human-gold pairs in this workspace. The target refers to human-rated pairs, not scraped clauses. Candidate and synthetic data are distinct states.');
}
// 6. Annotation
{
 const s=base('Human annotation and adjudication');
 text(s,'INDEPENDENT FIRST',74,166,430,25,{size:'11pt',color:C.green,bold:true});text(s,'Annotator A',74,211,260,36,{size:'21pt',bold:true});text(s,'Annotator B',704,211,400,36,{size:'21pt',bold:true});text(s,'One rating per account per pair.\nBlind scores and rationale.',74,260,495,68,{size:'16pt'});text(s,'At least two independent ratings\nbefore researcher adjudication.',704,260,430,68,{size:'16pt'});
 line(s,75,355,510,2,C.line);text(s,'1–10',74,391,230,65,{size:'38pt',color:C.green,bold:true});text(s,'10 means the meaning tends to be preserved.\nIt does not certify legal equivalence.',280,399,650,58,{size:'17pt'});
 rect(s,74,498,1100,92,C.white,{stroke:C.line,radius:true});text(s,'Agreement is reported, not hidden',94,514,500,26,{size:'17pt',bold:true});text(s,'Ordinal Krippendorff α stays “insufficient” until enough items have multiple ratings.',94,552,1015,24,{size:'14pt',color:C.muted});notes(s,'Describe the 1–10 scale cautiously. A researcher can adjudicate only after two real ratings. The agreement endpoint computes ordinal alpha when enough units exist; no agreement metric is currently available.');
}
// 7. Model
{
 const s=base('Model and baseline workflow');
 const yy=180;const names=[['TF-IDF','Word / n-gram cosine'],['LaBSE','Sentence embedding cosine'],['MPNet','Multilingual embedding cosine'],['NyayaLens-XLMR','Paired XLM-R regression']];
 names.forEach((a,i)=>{const x=70+i*295;rect(s,x,yy,260,126,i===3?C.forest:C.white,{stroke:C.line,radius:true});text(s,a[0],x+18,yy+17,225,32,{size:'18pt',color:i===3?C.white:C.green,bold:true});text(s,a[1],x+18,yy+63,224,45,{size:'13pt',color:i===3?'#D4E4DC':C.muted});});
 text(s,'Original + simplified pair',70,357,320,36,{size:'20pt',bold:true});text(s,'→',400,357,55,34,{size:'23pt',color:C.green,bold:true,align:'center'});text(s,'Regression head',470,357,270,36,{size:'20pt',bold:true});text(s,'→',755,357,55,34,{size:'23pt',color:C.green,bold:true,align:'center'});text(s,'Score in [1, 10]',830,357,330,36,{size:'20pt',bold:true});
 text(s,'Grouped by document / provision',72,458,440,30,{size:'16pt',color:C.green,bold:true});text(s,'Train → validation checkpoint selection → locked test',72,500,820,30,{size:'17pt'});text(s,'No checkpoint trained yet · baseline model downloads optional',72,558,970,28,{size:'13pt',color:C.red,bold:true});text(s,'Model references: XLM-R [2], LaBSE [3], multilingual MPNet [4]',72,612,1000,20,{size:'10pt',color:C.muted});notes(s,'Explain that all methods must use the same locked test pair IDs. The XLM-R head is trained only on adjudicated human data. TF-IDF fits vocabulary on training rows. LaBSE and MPNet downloads require internet or cached checkpoints. References: [2] Conneau et al. 2020; [3] Feng et al. 2022; [4] Sentence Transformers model card.');
}
// 8. Evidence
{
 const s=base('Evidence layer: visible changes, cautious language');
 text(s,'ORIGINAL',74,160,450,25,{size:'10pt',color:C.green,bold:true});text(s,'The supplier shall deliver within 30 days.',74,205,515,64,{size:'21pt',bold:true});text(s,'SIMPLIFIED',704,160,450,25,{size:'10pt',color:C.green,bold:true});text(s,'The supplier may deliver within 60 days.',704,205,515,64,{size:'21pt',bold:true});line(s,640,177,2,116,C.line);
 rect(s,74,316,1100,140,C.white,{stroke:C.line,radius:true});text(s,'Possible obligation change',96,335,450,30,{size:'16pt',color:C.red,bold:true});text(s,'shall  →  may',96,382,320,37,{size:'22pt',bold:true});text(s,'Deadline difference',590,335,450,30,{size:'16pt',color:'#85631F',bold:true});text(s,'30 days  →  60 days',590,382,500,37,{size:'22pt',bold:true});
 text(s,'Rule-generated spans retain exact offsets in submitted text.',74,498,1020,33,{size:'19pt',bold:true});text(s,'Patterns are review prompts, not legal determinations. Missing flags do not prove preservation.',74,552,1100,30,{size:'14pt',color:C.muted});notes(s,'The displayed example is synthetic. The current evidence panel uses deterministic English/Hindi patterns and character spans. It labels each detector as a heuristic; it does not assert legal consequences.');
}
// 9. Experiments
{
 const s=base('Five experiments, one honest status');
 const ex=[['01','Baselines vs XLM-R','Same locked human-gold test set'],['02','English vs Hindi','Per-language metrics + sample counts'],['03','Domain generalization','Train one domain; hold out the other'],['04','Sanity checks','Identity, unrelated, hard-unrelated fixtures'],['05','Qualitative analysis','15 curated legally difficult cases']];
 ex.forEach((a,i)=>{const y=159+i*82;text(s,a[0],77,y,62,34,{size:'17pt',color:C.green,bold:true});text(s,a[1],150,y,370,34,{size:'18pt',bold:true});text(s,a[2],510,y,570,34,{size:'15pt',color:C.muted});text(s,i<3?'PENDING HUMAN GOLD':'FIXTURE DIAGNOSTIC',1035,y+2,175,25,{size:'9pt',color:i<3?C.red:'#85631F',bold:true,align:'right'});line(s,75,y+55,1128,1,C.line)});
 text(s,'Metrics: Pearson · Spearman · RMSE · MAE',77,602,900,27,{size:'17pt',color:C.forest,bold:true});notes(s,'All five experiments have code/protocol representations. Human-gold correlations remain pending. Sanity and error fixtures are not gold. The API run record does not claim a run until the CLI generates and saves an output.');
}
// 10. Database and roles
{
 const s=base('PostgreSQL, provenance, and project roles');
 text(s,'RELATIONAL SOURCE OF TRUTH',74,160,500,25,{size:'11pt',color:C.green,bold:true});
 const blocks=[['Source document','URL · terms · hash'],['Sentence pair','text · group · status'],['Annotation','score · tags · rationale'],['Adjudication','gold score · disagreement'],['Experiment + audit','config · metrics · actor']];
 blocks.forEach((a,i)=>{const y=205+i*69;rect(s,74,y,500,52,i===0?C.mint:C.white,{stroke:C.line,radius:true});text(s,a[0],92,y+8,228,25,{size:'15pt',bold:true});text(s,a[1],335,y+10,225,23,{size:'11pt',color:C.muted});});
 line(s,650,163,2,390,C.line);text(s,'ROLE ACCESS',710,160,390,25,{size:'11pt',color:C.green,bold:true});[['Admin','Users · records · audit'],['Annotator','Queue · one rating per pair'],['Researcher','Review · adjudicate · export · run protocol']].forEach((a,i)=>{const y=216+i*99;text(s,a[0],710,y,190,32,{size:'19pt',bold:true});text(s,a[1],710,y+39,470,36,{size:'14pt',color:C.muted})});
 text(s,'SQLAlchemy + Alembic · pgvector HNSW cosine index',74,593,1050,30,{size:'16pt',color:C.forest,bold:true});notes(s,'PostgreSQL stores the source text, provenance and labels. pgvector is enabled and embeddings are supplementary. Admin provisions accounts. Annotators cannot alter another user’s submission. Researchers adjudicate after two ratings.');
}
// 11. Error cases
{
 const s=base('Fifteen challenge cases are fixtures, not findings');
 const categories=['Obligation / permission','Omission and hallucination','Contradiction / negation','Condition and exception','Geographic scope','Deadline and amount','Party / entity','Hindi negation and condition','Cross-reference'];
 categories.forEach((x,i)=>{const col=i<5?0:1;const row=col?i-5:i;const x0=75+col*585,y=161+row*73;text(s,String(i+1).padStart(2,'0'),x0,y,48,30,{size:'13pt',color:C.green,bold:true});text(s,x,x0+60,y,480,35,{size:'17pt',bold:true});line(s,x0+60,y+42,445,1,C.line)});
 rect(s,75,548,1110,58,C.pale,{radius:true});text(s,'Their detector outputs are qualitative software diagnostics; success rates are not human error metrics.',94,565,1070,29,{size:'14pt',color:'#6C531D',bold:true});notes(s,'The project has 15 curated challenge fixtures across the required categories. Curator-authored expected tags are used to check rules. They are not human gold, not quotations from statutes and not empirical legal-risk performance.');
}
// 12. Results and next steps
{
 const s=ppt.slides.add();s.background.fill=C.forest;text(s,'RESULTS STATUS',70,48,700,28,{size:'11pt',color:'#B7D2C5',bold:true});text(s,'No human-gold metrics yet',70,104,1100,64,{size:'34pt',color:C.white,bold:true});
 const stats=[['0','verified gold pairs'],['0','trained checkpoints'],['0','human agreement estimates']];stats.forEach((a,i)=>{const x=72+i*380;text(s,a[0],x,225,160,76,{size:'46pt',color:'#E6C386',bold:true});text(s,a[1],x,304,280,42,{size:'16pt',color:C.white})});
 line(s,72,380,1120,1,'#49665C');text(s,'NEXT RESEARCH STEPS',72,416,520,25,{size:'11pt',color:'#B7D2C5',bold:true});text(s,'Verify source terms → collect 300+ English/Hindi pairs → obtain two independent ratings → adjudicate → train and evaluate grouped splits.',72,456,1080,70,{size:'18pt',color:C.white,bold:true});
 text(s,'[1] JUDGEBERT · EMNLP 2025 · aclanthology.org/2025.emnlp-main.5/',72,565,1050,22,{size:'10pt',color:'#C7DAD0'});text(s,'[2] XLM-R · ACL 2020     [3] LaBSE · ACL 2022     [4] multilingual MPNet model card',72,594,1090,22,{size:'10pt',color:'#C7DAD0'});text(s,'NYAYALENS · research workbench · not legal advice',72,660,960,20,{size:'9pt',color:'#B7CFC4'});notes(s,'Close with the actual state: no gold data, no trained checkpoint, no research metric. Human collection and source/legal terms review require the student team. References: [1] https://aclanthology.org/2025.emnlp-main.5/; [2] https://aclanthology.org/2020.acl-main.747/; [3] https://aclanthology.org/2022.acl-long.62/; [4] https://huggingface.co/sentence-transformers/paraphrase-multilingual-mpnet-base-v2');
}
const build='reports/deck_build';await fs.mkdir(build,{recursive:true});await fs.mkdir('reports/deck_render',{recursive:true});
for(let i=0;i<ppt.slides.items.length;i++){const slide=ppt.slides.items[i];const png=await ppt.export({slide,format:'png',scale:1});await fs.writeFile(`${build}/slide-${String(i+1).padStart(2,'0')}.png`,new Uint8Array(await png.arrayBuffer()));}
const out='reports/deck_build/NyayaLens_project_draft.pptx';await (await PresentationFile.exportPptx(ppt)).save(out);console.log(JSON.stringify({slides:ppt.slides.items.length,draft:out}));
