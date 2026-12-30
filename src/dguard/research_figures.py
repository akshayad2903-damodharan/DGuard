"""Local dual-format charts. All axes start at zero."""
from functools import lru_cache
from html import escape
from PIL import Image, ImageDraw, ImageFont

COLORS = ["#155499", "#00836b", "#cc5020", "#7046ae", "#986302", "#aa3078", "#385563"]
INK = "#172e45"


@lru_cache
def font(size):
    for face in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(face, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


class Chart:
    def __init__(self, title, subtitle):
        self.image = Image.new("RGB", (1440, 840), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 840">',
                    '<rect width="1440" height="840" fill="white"/>']
        self.label(50, 52, title, 35)
        self.label(50, 102, subtitle, 23)

    def label(self, x, y, value, size=20, color=INK):
        self.draw.text((x,y), str(value), font=font(size), fill=color, anchor="lm")
        self.svg.append(f'<text x="{x}" y="{y}" dominant-baseline="central" '
                        f'font-family="Arial,sans-serif" font-size="{size}" fill="{color}">{escape(str(value))}</text>')

    def line(self, points, color, width=3):
        self.draw.line(points, fill=color, width=width)
        coords = " ".join(f"{x:.2f},{y:.2f}" for x,y in points)
        self.svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="{width}"/>')

    def save(self, path):
        self.image.save(path.with_suffix(".png"))
        path.with_suffix(".svg").write_text("".join(self.svg)+"</svg>", encoding="utf8")


def figures(root, key, data):
    directory = root/"figures"/key
    directory.mkdir(parents=True, exist_ok=True)
    context, ops = data["context"], data["operations"]
    subtitle = f'{key}   /   {ops["Hybrid"]["N"]} inputs   /   {context["Hybrid"]["N"]} eligible'
    def bars(name, title, rows, fields, percent=False):
        chart = Chart(title, subtitle)
        for j,field in enumerate(fields):
            chart.label(50+330*j, 158, field, 22, COLORS[j])
        maximum = 1 if percent else max(max(row) for row in rows.values()) or 1
        step = 565/len(rows)
        for i,(label,values) in enumerate(rows.items()):
            y = 206+(i+.5)*step
            chart.label(45,y,label.replace("_"," "))
            for j,v in enumerate(values):
                level = y+(j-(len(fields)-1)/2)*step*.78/len(fields)
                x = 280+985*(v or 0)/maximum
                if v:
                    chart.line([(280,level),(x,level)],COLORS[j],int(min(30,step*.61/len(fields))))
                value = "NA" if v is None else f"{v:.2%}" if percent else f"{v:.3f}" if isinstance(v,float) else v
                chart.label(x+10,level,value,17)
        chart.label(280,805,f"Scale from 0 to {100 if percent else maximum:g}"+("%" if percent else ""))
        chart.save(directory/name)

    def compare(name,title,source,fields,percent=False):
        bars(name,title,{k:[v[f] for f in fields] for k,v in source.items()},fields,percent)
    compare("performance","Contextual detection on eligible lines",context,["precision","recall","F1"],True)
    compare("false-positive","False alerts per eligible negative",context,["FPR"],True)
    compare("work","Human interventions with shared holds",ops,["anomaly","uncertainty","quarantine"])
    compare("routes","Decisions with shared holds",ops,["accepted","flagged","quarantine"])
    compare("release","Suspicious lines entering Silver with shared holds",ops,["suspicious_silver"])
    chart = Chart("Confusion matrices   /   actual rows by predicted columns",subtitle)
    for i,(method,row) in enumerate(dict(**context,Structural=data["structural"]).items()):
        x,y = 50+350*(i%4),185+310*(i//4)
        chart.label(x,y,method,25)
        for j,text in enumerate(["Pred +","Pred -"]):
            chart.label(x+93+j*110,y+47,text)
            chart.label(x,y+105+j*74,["True +","True -"][j])
            for h,field in enumerate([["TP","FN"],["FP","TN"]][j]):
                left,top=x+80+h*110,y+105+j*74
                chart.line([(left,top),(left+104,top)],COLORS[1 if h==j else 2],68)
                chart.label(left+20,top,row[field],24,"white")
    chart.label(50,790,"Structural uses all inputs. Other panels use eligible lines.")
    chart.save(directory/"matrices")
    for kind,name,title in [("legitimate","novelty","False alert rate by legitimate cohort"),
                            ("suspicious","types","Recall by suspicious type")]:
        methods=["Stats","Forest","Hybrid"]
        bars(name,title,{f'{k} ({v["Hybrid"]["n"]})':[v[m]["rate"] for m in methods]
                         for k,v in data["cohorts"].items() if v["kind"]==kind},methods,True)
    runtime=data["run"]["times"]
    bars("runtime","Measured seconds by component",{
        k:[runtime[f]] for k,f in zip(["CSV ingest","Validation","History updates","Other context",
        "Inference","Scoring","Decision","Routing"],["file_ingest","validation","index_updates",
        "context_less_index_updates","inference","scoring","decision","routing"])},["seconds"])
    bars("overlap","Detector intersections on eligible lines",data["overlap"],
         ["Both","Statistics only","Forest only","Neither"])

    def curves(name,title,series,xname,ymax=1,xmax=1):
        chart=Chart(title,subtitle)
        for i in range(6):
            y=723-i*100
            chart.line([(135,y),(1350,y)],"#d3dfe8",2)
            chart.label(33,y,f"{i*ymax/5:.4g}")
            chart.label(123+i*243,756,f"{i*xmax/5:g}")
        for i,(label,(xs,ys)) in enumerate(series.items()):
            chart.label(50+i*(1350//len(series)),165,label,21,COLORS[i])
            chart.line([(135+1215*x/xmax,723-500*y/ymax) for x,y in zip(xs,ys)],COLORS[i])
        chart.label(580,808,xname)
        chart.save(directory/name)
    for name,title,x in [("roc","True positive rate by false positive rate","False positive rate"),
                         ("pr","Precision by recall","Recall")]:
        curves(name,title,{f'{m} ({v["available"]})':v[name] for m,v in data["ranking"].items()},x)
    curves("selective","Suspicious fraction among lowest-risk eligible releases",
           {"Hybrid without blocked rows":data["selective"]},"Fraction of all inputs",
           max(data["selective"][1])*1.05 or 1)
    hist=data["distributions"]
    curves("scores","Available score counts by ten-point bin",
           {k:(range(5,100,10),v) for k,v in hist.items()},"Score bin midpoint",max(map(max,hist.values())),100)
