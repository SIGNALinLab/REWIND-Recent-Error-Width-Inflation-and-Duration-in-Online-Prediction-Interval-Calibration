"""Create the two vector figures and numerical TeX rows from generated results."""
import argparse,csv,json
from decimal import Decimal,localcontext
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from clocks import MIN,G,DAY

ROOT=Path(__file__).resolve().parents[1];REF=ROOT/'reference'
def load(p):return pd.read_csv(p,float_precision='round_trip')
def time(t):return pd.to_datetime(int(t),utc=True).strftime('%H:%M')
def num(x,n):return f'{float(x):.{n}f}'
def integer(x):return f'{int(x):,}'.replace(',',r'{,}')
def pct(x):
    with localcontext() as ctx:
        ctx.prec=85
        return format(100*Decimal(x),'.3f')+r'\%'
def savefig(fig,out,name):
    fig.savefig(out/(name+'.pdf'),metadata={'CreationDate':None,'ModDate':None},facecolor='white')
    fig.savefig(out/(name+'.svg'),metadata={'Date':None},facecolor='white')
    plt.close(fig)

def figures(res,out):
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'axes.titlesize':9,'axes.labelsize':8,
                         'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#74838a',
                         'axes.titleweight':'bold','xtick.color':'#293a42','ytick.color':'#293a42',
                         'svg.fonttype':'none','svg.hashsalt':'math-study-step3','pdf.fonttype':42,'axes.axisbelow':True})
    s=json.loads((res/'study-summary.json').read_text())
    a,b,t=s['peak_source_a'],s['peak_source_b'],s['peak_issue_ns']
    meta=json.loads((REF/'focal-event.json').read_text())
    numbers=load(res/'german-native-selected.csv.gz')
    q=numbers[(numbers.split=='test')&(numbers.case_id==meta['case'])&(numbers.engine==meta['engine'])&(numbers.lead_min==meta['lead_min'])]
    early=q[['source_issue_ns','z']].drop_duplicates().sort_values('source_issue_ns')
    early=early[(early.source_issue_ns>=a-2*G)&(early.source_issue_ns<=b+G)]
    peak=load(res/'focal-duration.csv')
    aggreg=peak.groupby('issue_ns')[['slots_a','slots_b','extreme_slots']].sum()
    used=aggreg[(aggreg.slots_a+aggreg.slots_b)>0]
    shown=aggreg[(aggreg.index>=used.index.min()-G)&(aggreg.index<=used.index.max()+G)]
    widths=load(res/'width-reconstructions.csv.gz')
    w=widths[(widths.case_id==meta['case'])&(widths.engine==meta['engine'])&(widths.lead_min==meta['lead_min'])&(widths.method=='pace')&(widths['split']=='test')]
    wp=w.pivot(index='issue_ns',columns='seed',values='saved_endpoint_width_kw').loc[shown.index]/1000.
    fig,axs=plt.subplots(1,3,figsize=(7.08,2.82),gridspec_kw={'width_ratios':[.88,1.13,1.15]})
    fig.subplots_adjust(left=.075,right=.985,bottom=.31,top=.82,wspace=.48)
    teal='#126b70';rust='#ac4827';other='#c3ccd1'
    ax=axs[0];xx=np.arange(len(early))
    for i,(_,r) in enumerate(early.iterrows()):
        color=teal if r.source_issue_ns==a else rust if r.source_issue_ns==b else '#697782'
        ax.vlines(i,1,r.z,color=color,alpha=.55);ax.scatter(i,r.z,s=22,color=color,zorder=3)
    ax.set_yscale('log');ax.set_ylim(.8,18000);ax.set_xticks(xx,[time(k) for k in early.source_issue_ns],rotation=50,ha='right')
    ax.set_ylabel('Absolute error / source scale');ax.set_xlabel('Source issue (UTC)');ax.set_title('(a)  Source scores',loc='left')
    ax=axs[1];x=np.arange(len(shown))
    ax.bar(x,shown.slots_a,color=teal,label=time(a)+' source');ax.bar(x,shown.slots_b,bottom=shown.slots_a,color=rust,label=time(b)+' source')
    ax.bar(x,shown.extreme_slots-shown.slots_a-shown.slots_b,bottom=shown.slots_a+shown.slots_b,color=other,label='Other extremes')
    ax.set_ylim(0,15.6);ax.set_yticks([0,5,10,15]);ax.set_ylabel('Selected slots');ax.set_title('(b)  Source selection',loc='left')
    ax.set_xticks(x,[time(k) for k in shown.index],rotation=50,ha='right');ax.set_xlabel('Forecast issue (UTC)')
    ax.legend(loc='upper center',bbox_to_anchor=(.51,-.38),ncol=2,frameon=False,fontsize=6.2,handlelength=1.0,columnspacing=.7)
    ax=axs[2]
    for j,seed in enumerate(wp.columns):
        ax.plot(x,wp[seed],color=('#185a73','#af512c','#54a3a0')[j],marker=('o','s','^')[j],lw=1.25,ms=3.5,label=str(seed))
    ax.set_xticks(x,[time(k) for k in shown.index],rotation=50,ha='right');ax.set_xlabel('Forecast issue (UTC)')
    ax.set_ylabel('Interval width (MW)');ax.set_title('(c)  Issued width',loc='left')
    ax.legend(loc='upper center',bbox_to_anchor=(.50,-.38),ncol=3,frameon=False,fontsize=6.2,columnspacing=.5,handlelength=1.1)
    for ax in axs:ax.grid(axis='y',alpha=.28,lw=.55)
    savefig(fig,out,'german-source-to-width')
    g=load(res/'matched-width-groups.csv');g=g[g.level=='utility']
    fig,axs=plt.subplots(2,2,figsize=(6.9,3.85),sharex=True,sharey=True)
    fig.subplots_adjust(left=.10,right=.98,top=.81,bottom=.13,wspace=.16,hspace=.32)
    for idx,(util,fam) in enumerate((u,f) for u in ('Germany','Aalborg') for f in ('model median','past load')):
        ax=axs.flat[idx];ax.set_title(f"{util} · {fam} center",loc='left');ax.axhline(1,lw=.8,color='#59656f',ls='--')
        for j,(th,ss) in enumerate(g[(g.utility==util)&(g.family==fam)].groupby('threshold')):
            ss=ss.set_index('band').loc[['0','1','2+']]
            x=np.arange(3)+(j-1)*.14
            ax.errorbar(x,ss['median'],yerr=np.vstack([ss['median']-ss.q25,ss.q75-ss['median']]),fmt=('o','s','^')[j],
                        ms=4.6,elinewidth=1.1,capsize=2.2,color=('#145e77','#b04e2c','#518b5e')[j],label=f'{th:g} × half-width')
        ax.set_xticks([0,1,2],['0','1','2+']);ax.set_xlim(-.4,2.4);ax.set_ylim(0,5.4);ax.set_yticks([0,1,2,3,4,5])
        ax.grid(axis='y',alpha=.25,lw=.5)
    for ax in axs[:,0]:ax.set_ylabel('PACE / ACI width')
    for ax in axs[-1]:ax.set_xlabel('Large errors among latest three')
    fig.legend(*axs[0,0].get_legend_handles_labels(),loc='upper center',ncol=3,frameon=False,bbox_to_anchor=(.52,1.),fontsize=8)
    savefig(fig,out,'matched-width-ratios')

def numerical(res,out):
    j=json.loads((res/'study-summary.json').read_text());dt=json.loads((res/'duration-tests.json').read_text())
    f=load(res/'focal-duration.csv');front=list(csv.DictReader((res/'front-table.csv').open()))
    of=load(res/'offset-summary.csv').query("cohort=='all'").set_index('method')
    sc=load(res/'source-scale-ratios.csv').query("split=='all'").set_index('method')
    w=load(res/'width-reconstructions.csv.gz');meta=json.loads((REF/'focal-event.json').read_text())
    p=w.query("method=='pace'").loc[lambda df:(df.case_id==meta['case'])&(df.engine==meta['engine'])&(df.lead_min==meta['lead_min'])&(df.issue_ns==j['peak_issue_ns'])]
    m=load(res/'matched-width-groups.csv').query("level=='utility'")
    excl=load(res/'matched-exclusions.csv');ex=excl[excl.family=='model median'].set_index(['utility','status']).issues
    plan=json.loads((ROOT/'analysis-plan.json').read_text())
    dk=load(res/'prespecified-aalborg-crosscheck.csv').set_index('metric')['recomputed']
    frozen=load(REF/'threshold-roundoff.csv')
    resmap=dict(ExtremeT=str(plan['native_extreme']['strict_threshold']),Front='',
      AllWidth=integer(j['traced']),PassWidth=integer(j['passed']),ExactWidth=integer(j['width_exact']),
      WidthDis=num(j['width_max_abs']/1e-10,3),AllDE=integer(j['total_pace_de']),AllDK=integer(j['total_pace_dk']),
      Native=integer(j['native']),Slots=integer(j['slots']),ExtSlots=integer(j['extreme_slots']),AgeExt=integer(j['extreme_ages_exact']),
      ExtIntervals=integer(j['native_with_extreme']),FractionIntervals=num(100*j['native_with_extreme']/j['native'],2),
      AgeMedian=integer(j['age_extreme_eligible_median']),AgeMax=integer(j['age_extreme_eligible_max']),
      AgeUnknown=integer(j['slots']-j['all_age_exact']),HistExt=integer(j['extreme_hist']),
      Counts=', '.join(integer(j['native_counts'][str(k)]) for k in range(6)),
      SourceA=time(j['peak_source_a']),SourceB=time(j['peak_source_b']),PeakTime=time(j['peak_issue_ns']),
      SourceDate=pd.to_datetime(j['peak_issue_ns'],utc=True).strftime('%d %B %Y'),
      ZA=num(j['peak_z'][0],2),ZB=num(j['peak_z'][1],2),AgeA=j['peak_ages'][0],AgeB=j['peak_ages'][1],
      PeakBySeed=', '.join(map(str,j['peak_a_by_seed'])),PeakN=sum(j['peak_a_by_seed']),PeakNAll=len(j['model_seeds'])*5,
      PeakWidth=integer(round(float(p.saved_endpoint_width_kw.max()))),MinWindow=10,PoolCap=150,
      DTest=integer(dt['age_cases']),DParams=integer(dt['parameter_sets']),DSingle=integer(dt['single_extreme_cases']),PackTests=integer(dt['packing_queries']),
      ZeroNative=integer(of.loc['pace','zero_native']),PairN=integer(of.loc['pace','pairs']),
      SmallOffset=num(of.loc['pace_add_nominal','median'],5),BigOffset=num(of.loc['pace_add_10pct','median'],5),
      SmallIqr=', '.join(num(of.loc['pace_add_nominal',s],5) for s in ['q25','q75']),
      BigIqr=', '.join(num(of.loc['pace_add_10pct',s],5) for s in ['q25','q75']),
      CapVals=', '.join(num(of.loc[s,'cap_median'],2) for s in ['pace','pace_add_nominal','pace_add_10pct']),
      DECoh=integer(ex['Germany','ok']),DKCoh=integer(ex['Aalborg','ok']),
      DETotal=integer(ex['Germany'].sum()),DKTotal=integer(ex['Aalborg'].sum()),
      DEEarly=integer(ex['Germany','three_same_run_labels_unavailable']),DEGap=integer(ex['Germany','release_order_uncertified']),
      DEMissing=integer(ex['Germany','recent_label_without_saved_same_run_ACI']),DKEarly=integer(ex['Aalborg','three_same_run_labels_unavailable']),
      DKCustomers=integer(dk['customers']),DKWins=integer(dk['aci_wins']),DKGain=num(100*dk['relative_gain'],2),
      PValue=num(dk['two_sided_p']/1e-8,3),ACIRef=integer(front[0]['aci_extremes']),
      MissPath=', '.join(str(x['consecutive_misses']) for x in front),RoundCases=len(frozen))
    seeds=load(res/'initial-seed-counts.csv')
    resmap['SeedsText']='. '.join(str(seed)+r' gives '+', '.join(r'\(('+str(row.affected_all)+','+str(row.affected_selected)+r')\)' for row in group.itertuples()) for seed,group in seeds.groupby('seed'))
    av=json.loads((res/'independent-audit.json').read_text());resmap['RawCheck']=integer(av['raw_verified_focal_slot_ages'])
    cp=list(csv.DictReader((res/'prespecified-aalborg-crosscheck.csv').open()))
    for entry,key in [('mean_difference','Mean'),('relative_gain','Gain')]:
        row=next(v for v in cp if v['metric']==entry)
        resmap[key+'Saved']=row['saved'];resmap[key+'Now']=row['recomputed']
    resmap['Front']='\n'.join(' & '.join([r['k'],pct(r['expected_tracker_share']),format(Decimal(r['expected_count_all']),'.3f'),pct(r['probability_any_five']),r['aci_extremes']])+r' \\' for r in front)
    fl=f.groupby('issue_ns').agg({'slots_a':'sum','slots_b':'sum'});both=fl[(fl.slots_a+fl.slots_b)>0]
    pairaged=f.groupby('issue_ns').first().loc[both.index];birth=j['peak_source_b']+meta['lead_min']*MIN
    used=both[both.index>birth]
    resmap.update(PairCounts=', '.join(str(int(x)) for x in (used.slots_a+used.slots_b)),PairAges=', '.join(str(int(x)) for x in pairaged.loc[used.index,'age_b']),
                  FirstNo=time(int(used.index.max()+G)),PeakExtreme=sum(j['peak_extreme_by_seed']))
    for util,key in [('Germany','DE'),('Aalborg','DK')]:
        gm=m[(m.utility==util)&(m.family=='model median')&(m.threshold==1)].set_index('band').loc[['0','1','2+']]
        resmap[key+'Medians']=', '.join(num(x,2) for x in gm['median'])
        resmap[key+'BandCounts']=', '.join(integer(x) for x in gm.n)
    labels={'pace':'Native, model median','pace_median_ew_scale':'Smoothed, model median','pace_eq2_location_scale':'Smoothed, past load'}
    resmap['Scales']='\n'.join(' & '.join([lab]+[num(sc.loc[met,t],3) for t in ['q25','median','q75','q95','maximum']])+r' \\' for met,lab in labels.items())
    # Use sufficient decimal places to show which side of the nominal boundary each example occupies.
    resmap['FPRows']='\n'.join(' & '.join([str(row.n),str(row.k),str(row.rho_repr),format(Decimal(str(row.mass_decimal_80)),'.18f'),'N','Y' if row.exact_rule_with_binary_p_extreme else 'N','Y'])+r' \\' for row in pd.read_csv(REF/'threshold-roundoff.csv',dtype={'mass_decimal_80':str,'rho_repr':str}).itertuples())
    s='% Generated from the analysis files.\\n'.replace('\\n','\n')
    for k,v in resmap.items():s+=r'\newcommand{\v'+k+'}{'+str(v)+'}\n'
    (out/'numbers.tex').write_text(s,encoding='utf-8',newline='\n')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--results',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);numerical(a.results,a.out);figures(a.results,a.out)
