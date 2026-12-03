import csv
import statistics
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

def main():
    rows=list(csv.DictReader(open("results/runs.csv", newline="")))
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8,"pdf.fonttype":42,
                         "axes.spines.top":False,"axes.spines.right":False})
    fig, axes=plt.subplots(1,2,figsize=(6.9,2.48),sharex=True,sharey=True)
    style=[("deadline","D","#777777","d","--"),("free","F","#8464a2","^",":"),
           ("class","C","#ac5721","s","-."),("reserve","R","#006e82","o","-")]
    rates=(30,65,100,140)
    for ax, stream, title in zip(axes,("heavy-burst","azure"),("(a)","(b)")):
        ax.plot([24,145],[24,145],color="#c8cccf",linewidth=.65,zorder=0)
        for pol,lab,col,mark,ls in style:
            sums=[]; cis=[]
            for rate in rates:
                vals=[float(r["good"]) for r in rows if r["mode"]=="cpu" and r["stream"]==stream and
                      int(r["rate"])==rate and r["policy"]==pol]
                assert len(vals)==8
                m=statistics.mean(vals); h=2.3646242515927844*statistics.stdev(vals)/(8**.5)
                sums.append(m);cis.append(h)
            if pol=="reserve":
                ax.fill_between(rates,[v-h for v,h in zip(sums,cis)],[v+h for v,h in zip(sums,cis)],
                                color=col,alpha=.13,linewidth=0)
            ax.plot(rates,sums,label=lab,color=col,marker=mark,markersize=4,linewidth=1.35,linestyle=ls)
        ax.text(.04,.92,title,transform=ax.transAxes,fontweight="bold")
        ax.set(xticks=rates,xlim=(24,146),ylim=(9,105),xlabel=r"$\lambda$ (req/s)")
        ax.yaxis.set_major_locator(MultipleLocator(20));ax.grid(axis="y",color="#dce2e3",linewidth=.55)
    axes[0].set_ylabel(r"$G$ (req/s)")
    axes[1].legend(loc="upper right",ncol=4,handlelength=1.2,columnspacing=.8,frameon=False,
                   handletextpad=.3,fontsize=7.5)
    fig.subplots_adjust(left=.087,right=.985,top=.976,bottom=.208,wspace=.13)
    fig.savefig(Path("paper/goodput.pdf"),metadata={"Creator":"Prefill reserve study","CreationDate":None})
    plt.close(fig)

if __name__=="__main__": main()

