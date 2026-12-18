"""Write all measured values, analytical probabilities, configuration constants and their source ledger."""
import argparse,csv,json,re,sys
from decimal import Decimal,localcontext
from fractions import Fraction
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'proof-tests'/'code'))
import settings as cfg  # Reads audited sources as text only.
D=Decimal
def records(p):
    with p.open(encoding='utf8',newline='') as h:return list(csv.DictReader(h))
def jread(p):return json.loads(p.read_text())
def integer(v):return f'{int(v):,}'.replace(',',r'{,}')
def fixed(v,n):return format(D(str(v)),f'.{n}f')
def fmt_time(ns):return pd.to_datetime(ns,utc=True).strftime('%H:%M')
def build(res,extra,out):
    out.mkdir(parents=True,exist_ok=True)
    data=jread(res/'study-summary.json');rows=[];macros={}
    cal='proof-tests/original/'; ref=ROOT/'reference'
    def piece(key,source,value,display=None,rule='identity'):
        idx=len(rows)+1
        code=(0x408000+idx)
        # Colors are only enabled for the independent audit typesetting pass.
        rgb=' '.join(str(((code>>bits)&255)/255) for bits in (16,8,0))
        tex=str(value) if display is None else str(display)
        rows.append(dict(id=idx,identifier=key,raw=str(value),source=source,calculation=rule,typeset=tex,rgb=code))
        return r'\DataPiece{'+rgb+'}{'+tex+'}'
    def single(key,source,value,display=None,rule='identity'):
        macros[key]=piece(key,source,value,display,rule)
    def sequence(key,source,values,fmt=str,rule='ordered components'):
        macros[key]=', '.join(piece(key+'['+str(i)+']',source,v,fmt(v),rule) for i,v in enumerate(values))
    st='results/study-summary.json'
    nums={'Native':'native','Slots':'slots','ExtIntervals':'native_with_extreme','ExtSlots':'extreme_slots','AgeMedian':'age_extreme_eligible_median','AgeMax':'age_extreme_eligible_max','AllWidth':'traced','ExactWidth':'width_exact'}
    for key,field in nums.items():single('v'+key,st,data[field],integer(data[field]),field)
    for key,v,description in [('AgeUnknown',data['slots']-data['all_age_exact'],'slots minus exact ages'),('PeakN',sum(data['peak_a_by_seed']),'sum of older source counts'),('PeakNAll',len(data['model_seeds'])*cfg.TOP,'seeds times selected slots')]:
        single('v'+key,st,v,integer(v),description)
    for key,field in [('SourceA','peak_source_a'),('SourceB','peak_source_b'),('PeakTime','peak_issue_ns')]:
        single('v'+key,st,data[field],fmt_time(data[field]),field+' on the shifted PreDist calendar, read as UTC')
    single('vSourceDate',st,data['peak_issue_ns'],pd.to_datetime(data['peak_issue_ns'],utc=True).strftime('%d %B %Y'),'published PreDist calendar date, read as UTC')
    for i,key in enumerate(['ZA','ZB']):single('v'+key,st,data['peak_z'][i],fixed(data['peak_z'][i],2),'standardized focal score')
    for i,key in enumerate(['AgeA','AgeB']):single('v'+key,st,data['peak_ages'][i])
    sequence('vPeakBySeed',st,data['peak_a_by_seed'])
    single('vNewerCount',st,sum(data['peak_b_by_seed']),rule='sum of newer-source selected slots at peak')
    fc=pd.read_csv(res/'focal-duration.csv').groupby('issue_ns').agg(slots_a=('slots_a','sum'),slots_b=('slots_b','sum'),age_b=('age_b','first'))
    both=fc[(fc.index>data['peak_source_b']+jread(ref/'focal-event.json')['lead_min']*60_000_000_000)&((fc.slots_a+fc.slots_b)>0)]
    sf='results/focal-duration.csv'
    sequence('vPairCounts',sf,list(both.slots_a+both.slots_b))
    sequence('vPairAges',sf,[int(x) for x in both.age_b])
    single('vLastPairAge',sf,int(both.age_b.max()),rule='last observed younger-source age with a positive combined count after strict release')
    t=next(int(t) for t,r in fc.iterrows() if t>both.index.max() and r.slots_a+r.slots_b==0)
    single('vFirstNo',sf,t,fmt_time(t),'next observed issue with neither source')
    maxwidth=pd.read_csv(res/'width-reconstructions.csv.gz',float_precision='round_trip')
    event=jread(ref/'focal-event.json')
    w=maxwidth[(maxwidth.case_id==event['case'])&(maxwidth.engine==event['engine'])&(maxwidth.lead_min==event['lead_min'])&(maxwidth['split']=='test')&(maxwidth.issue_ns==data['peak_issue_ns'])&(maxwidth.method=='pace')].saved_endpoint_width_kw.max()
    single('vPeakWidth','results/width-reconstructions.csv.gz',w,integer(round(w)),'maximum focal width over seeds, rounded to kW')
    def sci(v,n):
        a,b=format(D(str(v)),f'.{n}E').split('E')
        return a+r'\times10^{'+str(int(b))+'}'
    single('vDisFull',st,data['width_max_abs'],sci(data['width_max_abs'],3),'maximum absolute reconstructed width difference in kW')
    raw=jread(res/'independent-audit.json')['raw_verified_focal_slot_ages'];single('vRawCheck','results/independent-audit.json',raw,integer(raw))
    plan=jread(ROOT/'analysis-plan.json')
    single('vExtremeT','analysis-plan.json',plan['native_extreme']['strict_threshold'])
    single('cHistoryWindow','analysis-plan.json',plan['matched_recent']['window'])
    for key,value in zip(('One','Two','Three'),plan['matched_recent']['thresholds']):single('cTheta'+key,'analysis-plan.json',value)
    fr=records(res/'front-table.csv');front=[]
    with localcontext() as cx:
        cx.prec=95
        for row in fr:
            cells=[]
            for field in ['k','expected_tracker_share','expected_count_all','probability_any_five','aci_extremes']:
                v=row[field]
                fmt=(fixed(100*D(v),3)+r'\%') if field in ('expected_tracker_share','probability_any_five') else fixed(v,3) if field=='expected_count_all' else v
                cells.append(piece('front/'+row['k']+'/'+field,'results/front-table.csv',v,fmt,field))
            front.append(' & '.join(cells)+r' \\')
    macros['vFront']='\n'.join(front)
    level_source='results/effective-levels.csv'
    lev=records(res/'effective-levels.csv')
    def format_ratio(v, places):
        f=Fraction(v)
        with localcontext() as ctx:
            ctx.prec=max(len(str(f.numerator)), len(str(f.denominator)))+places+8
            return format(D(f.numerator)/D(f.denominator),f'.{places}f')
    decays=list(dict.fromkeys(x['decay'] for x in lev))
    macros['vLevelDecayHeads']=' & '.join(piece('level/decay/'+v,level_source,v,format_ratio(v,2),'illustrative decay') for v in decays)
    assert len({k['miss_decrement'] for k in lev})==1
    step=lev[0]['miss_decrement']
    single('vMissStep',level_source,step,format_ratio(step,3),'gamma times one minus target miscoverage')
    level_rows=[]
    for rr in dict.fromkeys(x['r'] for x in lev):
        members=[x for x in lev if x['r']==rr]
        assert [x['decay'] for x in members]==decays
        prefix='level/r'+rr+'/'
        cells=[piece(prefix+'r',level_source,rr,rr,'number of separated recent scores')]
        for x in members:
            if x['pace_branch']=='upper':
                cells.append(r'\emph{upper}')
            else:
                cells.append(piece(prefix+'pace/'+x['decay'],level_source,x['pace_effective_exact'],format_ratio(x['pace_effective_exact'],3),'older strict weighted level before rounding'))
        base=members[0]
        for col in ('alpha_after_misses','aci_effective_exact','aci_rank','older_count'):
            assert len({x[col] for x in members})==1
        for col in ('alpha_after_misses','aci_effective_exact'):
            cells.append(piece(prefix+col,level_source,base[col],format_ratio(base[col],3),col))
        rank=piece(prefix+'rank',level_source,base['aci_rank'],rule='one-based higher rank')
        remain=piece(prefix+'older',level_source,base['older_count'],rule='older buffer size')
        cells.append(rank+' of '+remain)
        level_rows.append(' & '.join(cells)+r' \\')
    macros['vLevelRows']='\n'.join(level_rows)
    sequence('vMissPath','results/front-table.csv',[r['consecutive_misses'] for r in fr])
    source='results/source-scale-ratios.csv'
    scale_rows={r['method']:r for r in records(res/Path(source).name) if r['split']=='all' and r['window']=='all'}
    methods=['pace','pace_median_ew_scale','pace_eq2_location_scale']
    for key,field in [('vScaleMedians','median'),('vScaleMaxima','maximum')]:
        sequence(key,source,[scale_rows[m][field] for m in methods],lambda x:fixed(x,3),field+' in native, smoothed median, smoothed past-load order')
    theory=jread(res/'theory-constants.json');src='results/theory-constants.json'
    for key,field in [('vRangeLow','range_min'),('vRangeHigh','range_max'),('vOdds','odds'),('vGridStep','step')]:
        single(key,src,theory[field],rule=field+' from analytical formulas and study configuration')
    sequence('vBoundAges',src,theory['bound_ages'],rule='integer universal age ceiling')
    single('vPairCeiling',src,theory['bound_ages'][1],rule='universal upper bound for the predeclared two-score block')
    sequence('vUniformWindows',src,theory['uniform_windows'],rule='equality window k/(1-p) for one, two and three upper scores')
    newplan=jread(ROOT/'adjacency-plan.json')
    single('vHighPrimary','adjacency-plan.json',newplan['primary_threshold'],rule='primary threshold fixed before examining pattern outcomes')
    sequence('vHighSens','adjacency-plan.json',[v for v in newplan['thresholds'] if v!=newplan['primary_threshold']],rule='prespecified sensitivity values for the new post hoc comparison')
    zr='results/zero-miss-widths.csv'
    for r in records(res/Path(zr).name):
        label='DE' if r['utility']=='Germany' else 'DK'
        key='ZeroPct' if r['family']=='model median' else 'PastPct'
        with localcontext() as ctx:
            ctx.prec=80
            raw=D(r['narrower'])*100/D(r['n'])
            single('v'+label+key,zr,raw,fixed(raw,1),r['narrower']+'/'+r['n']+' times 100')
    af='results/adjacent-width-groups.csv'
    groups=records(res/Path(af).name);tab=[]
    for utility in ('Germany','Aalborg'):
        for family in ('model median','past load'):
            subset=sorted((r for r in groups if r['utility']==utility and r['family']==family),key=lambda r:int(r['threshold']))
            for ix,r in enumerate(subset):
                cells=[utility if ix==0 and family=='model median' else '',family.capitalize() if ix==0 else '']
                for fld in ('threshold','lone_n','lone_median','adjacent_pair_n','adjacent_pair_median','pair_minus_lone'):
                    v=r[fld]
                    display=integer(v) if fld.endswith('_n') or fld=='threshold' else fixed(v,2) if v else '---'
                    cells.append(piece('adjacent/'+utility+'/'+family+'/'+r['threshold']+'/'+fld,af,v,display,fld))
                tab.append(' & '.join(cells)+r' \\')
            if not (utility=='Aalborg' and family=='past load'):tab.append(r'\addlinespace[2pt]')
    macros['vAdjRows']='\n'.join(tab)
    of={r['method']:r for r in records(res/'offset-summary.csv') if r['cohort']=='all'}
    osrc='results/offset-summary.csv'
    sequence('vCapVals',osrc,[of[m]['cap_median'] for m in ('pace','pace_add_nominal','pace_add_10pct')],lambda v:fixed(v,2),'median issue-specific theoretical cap')
    for key,m in [('SmallOffset','pace_add_nominal'),('BigOffset','pace_add_10pct')]:single('v'+key,osrc,of[m]['median'],fixed(of[m]['median'],5),m+' median width ratio')
    for key,f in [('ZeroNative','zero_native'),('PairN','pairs')]:single('v'+key,osrc,of['pace'][f],integer(of['pace'][f]),f)
    excl=records(res/'matched-exclusions.csv'); gr=records(res/'matched-width-groups.csv'); gs='results/matched-width-groups.csv';es='results/matched-exclusions.csv'
    for key,util in [('DE','Germany'),('DK','Aalborg')]:
        statuses={r['status']:int(r['issues']) for r in excl if r['family']=='model median' and r['utility']==util}
        for suffix,val in [('Coh',statuses['ok']),('Total',sum(statuses.values())),('Early',statuses['three_same_run_labels_unavailable'])]:
            single('v'+key+suffix,es,val,integer(val),util+' '+suffix)
        if key=='DE':
            for s,tag in [('release_order_uncertified','Gap'),('recent_label_without_saved_same_run_ACI','Missing')]:single('vDE'+tag,es,statuses[s],integer(statuses[s]),s)
        bands={r['band']:r for r in gr if r['level']=='utility' and r['utility']==util and r['family']=='model median' and float(r['threshold'])==1}
        for name,col,fmt in [('Medians','median',lambda v:fixed(v,2)),('BandCounts','n',integer)]:
            sequence('v'+key+name,gs,[bands[t][col] for t in ('0','1','2+')],fmt,util+' primary threshold '+col)
    dk={r['metric']:r['recomputed'] for r in records(res/'prespecified-aalborg-crosscheck.csv')};ds='results/prespecified-aalborg-crosscheck.csv'
    for key,f in [('DKWins','aci_wins'),('DKCustomers','customers')]:single('v'+key,ds,dk[f],integer(float(dk[f])),f)
    single('vDKGain',ds,dk['relative_gain'],fixed(100*D(dk['relative_gain']),2),'percent reduction')
    single('vSignFull',ds,dk['two_sided_p'],sci(dk['two_sided_p'],3),'exact two-sided sign test')
    scores={(r['utility'],r['method']):r for r in records(extra/'score-summary.csv')}
    ss='article/evidence/score-summary.csv'
    for t,u,m in [('GermanACI','Germany','aci_foundation_ew_scale'),('GermanPACE','Germany','pace_median_ew_scale'),('DanishACI','Aalborg','aci_foundation_ew'),('DanishPACE','Aalborg','pace_foundation_ew')]:
        v=scores[u,m]['mean_score'];single('v'+t,ss,v,fixed(v,3),u+' '+m+' unit-balanced mean')
    single('vGermanStations',ss,scores['Germany','aci_foundation_ew_scale']['units'])
    rr=[]
    for i,r in enumerate(records(ref/'threshold-roundoff.csv')):
        cells=[piece('boundary/'+str(i)+'/'+field,'reference/threshold-roundoff.csv',r[field],fixed(r[field],18) if field=='mass_decimal_80' else r[field],field) for field in ('n','k','rho_repr','mass_decimal_80')]
        cells += ['Y' if r[field]=='True' else 'N' for field in ('exact_rule_extreme','exact_rule_with_binary_p_extreme','code_extreme')]
        rr.append(' & '.join(cells)+r' \\')
    macros['vFPRows']='\n'.join(rr)
    def constant(key,v,file,line,display=None):
        single('c'+key,cal+file+':'+str(line),v,display,'parameter of the archived implementation')
    for name,sym,file,line in [
        ('MinWindow','WMIN','pace.py',20),('Cap','CAP','pace.py',19),('Size','N','pace.py',19),('Target','P','pace.py',19),
        ('DecayLo','RLO','pace.py',21),('FactorLo','ALO','pace.py',22),('FactorHi','AHI','pace.py',22),('Top','TOP','pace.py',73),
        ('CorrLo','CLO','pace.py',54),('CorrHi','CHI','pace.py',52),('Buffer','BUFFER','replay.py',43),
        ('Alpha','A0','replay.py',44),('Gamma','GAMMA','replay.py',51),('Retention','RETENTION','replay.py',19),
        ('FloorRate','BETA','deep_review.py',42),('BigRate','BETA_LARGE','deep_review.py',106)]:
        v=getattr(cfg,sym);constant(name,v,file,line,fixed(v,2) if name=='Alpha' else format(v,'f') if isinstance(v,D) else None)
    def match(file,pat):
        lines=(ref/file).read_text().splitlines()
        z=[(i+1,m.group(1)) for i,l in enumerate(lines) if (m:=re.search(pat,l))]
        assert len(z)>=1 and len({v for _,v in z})==1,(file,pat,z)
        return z[0]
    for name,file,pat in [('MuRetain','replay.py',r'mu=(\.[0-9]+)\*mu'),('MuNew','replay.py',r'mu=\.[0-9]+\*mu\+(\.[0-9]+)'),
                          ('Warm','replay.py',r'warm=(\d+)'),('History','replay.py',r'^HIST=(\d+)'),('Fitness','pace.py',r'fitness\[survived\] \+= (\.[0-9]+)'),
                          ('MixEps','pace.py',r'eps = (\.[0-9]+)'),('Recent','pace.py',r'deque\(maxlen=(\d+)\)'),('CovLo','pace.py',r'if cov < (\.[0-9]+)'),
                          ('CovHi','pace.py',r'elif cov > (\.[0-9]+)'),('CorrStep','pace.py',r'corr\*(1\.[0-9]+)'),('MutationPeriod','pace.py',r'cursor%(\d+)==0'),
                          ('Parents','pace.py',r'parents, kids = order\[:(\d+)\]')]:
        line,v=match(file,pat);constant(name,D(v),file,line,format(D(v),'f'))
    single('cFloorPower',cal+'deep_review.py:42',cfg.EPS,-cfg.EPS.adjusted(),'absolute floor as negative power of ten')
    for k,v in [('Lo',2*cfg.CLO*cfg.ALO),('Hi',2*cfg.CHI*cfg.AHI)]:single('cBound'+k,cal+'pace.py:21-22,51-54',v,format(v.normalize(),'f'),'twice the product of multiplier and correction endpoints')
    lead=tuple(map(int,re.search(r'LEADS = \((\d+), (\d+)\)',(ref/'benchmark.py').read_text()).groups()))
    step=int(re.search(r'^STEP=([\d_]+)',(ref/'source_data.py').read_text(),re.M).group(1).replace('_',''))
    for k,n in zip(('A','B'),lead):single('cDeLead'+k,'reference/benchmark.py + reference/source_data.py',n*step//60_000_000_000)
    gate=re.search(r'(55).{0,30}(65)',(ref/'data.py').read_text());assert gate
    for label,v in zip(('Lo','Hi'),gate.groups()):single('cDk'+label,'reference/data.py',v)
    barber_source='reference/barber-setting-2.json'
    barber=jread(ROOT/barber_source)
    for label,key in [('Choices','weight_choice_section'),('Simulations','simulations_section'),
                      ('Theorem','huber_theorem'),('Setting','simulation_setting'),
                      ('Atom','infinity_weight'),('Level','level'),('Lag','newest_observed_lag'),
                      ('Decay','decay')]:
        single('vBarber'+label,barber_source,barber[key],rule=key+' in the cited work')
    for label,history in zip(('A','B'),barber['prechange_history_lengths'],strict=True):
        single('vBarberChange'+label,barber_source,history,integer(history),'last index before the change')
    transition_source='results/barber-changepoints.csv'
    transitions={r['prechange_history']:r for r in records(res/'barber-changepoints.csv')}
    for label,history in zip(('A','B','Limit'),[*barber['prechange_history_lengths'],'unbounded'],strict=True):
        row=transitions[str(history)]
        single('vBarberLast'+label,transition_source,int(row['last_postchange_labels']),
               rule='last observed post-change label count; pre-change history '+str(history))
    # Read the width tolerances from the archived implementation, and check that
    # the saved-output analysis uses them in the same relative/absolute order.
    tolerance_pattern = r'rtol=([^,]+),atol=([^)]+)\)'
    archived = cfg.match(r'assert_allclose\(width\.sum\(\),2\*s\[i\]\*rad,' + tolerance_pattern, cfg.RV)
    analyzed = cfg.match(r'np\.isclose\(z.recomputed_kw,z.saved_endpoint_width_kw,' + tolerance_pattern,
                         (ROOT/'code/study.py').read_text(encoding='utf-8'))
    if tuple(map(D, archived)) != tuple(map(D, analyzed)):
        raise ValueError('Saved-width comparison tolerances differ from the archived implementation.')
    for key, value, description in zip(('vWidthRelTol', 'vWidthAbsTol'), map(D, archived),
                                        ('relative tolerance', 'absolute tolerance in kW'), strict=True):
        single(key, 'proof-tests/original/deep_review.py + code/study.py', value, sci(value,0),
               description + ' for agreement of the two width calculations')
    decision_path = 'article/evidence/aalborg-decision-audit.csv'
    decisions = {(row['criterion'], row['engine']): row
                 for row in records(extra/'aalborg-decision-audit.csv')}
    for key, criterion, engine, as_percent in [
            ('vGateN', 'non_tied_customers', 'all', False),
            ('vGateP', 'two_sided_sign', 'all', False),
            ('vGateGain', 'relative_gain', 'all', True),
            ('vGateCover', 'both_coverages', 'chronos2', True)]:
        value = D(decisions[criterion, engine]['threshold'])
        if criterion == 'both_coverages' and value != D(decisions[criterion, 'timesfm3']['threshold']):
            raise ValueError('The two engines have different coverage thresholds.')
        display = fixed(value * 100, 0) if as_percent else str(value)
        rule = 'prespecified ' + criterion + ' threshold' + (' as a percentage' if as_percent else '')
        single(key, decision_path + ' + proof-tests/original/analysis.py', value, display, rule)
    for name, engine in [('Chronos', 'chronos2'), ('Times', 'timesfm3')]:
        difference = D(decisions['both_model_directions', engine]['recomputed'])
        coverage = D(decisions['both_coverages', engine]['recomputed'])
        single('vDir' + name, decision_path, difference, fixed(difference, 3),
               engine + ' customer-balanced mean normalized score difference (PACE minus ACI)')
        single('vCov' + name, decision_path, coverage, fixed(coverage * 100, 2),
               engine + ' customer-balanced ACI coverage as a percentage')
    focal_source = 'reference/focal-event.json'
    case_id = event['case']
    if not re.fullmatch(r'[A-Za-z0-9_]+', case_id):
        raise ValueError('Unexpected character in the archived case identifier.')
    case_parts = []
    for index, token in enumerate(re.findall(r'[0-9]+|[^0-9]+', case_id)):
        if token.isdigit():
            case_parts.append(piece(f'vFocalCase[{index}]', focal_source, token,
                                    rule='numeric field of archived case identifier ' + case_id))
        else:
            case_parts.append(token.replace('_', r'\_'))
    macros['vFocalCase'] = ''.join(case_parts)
    single('vFocalLead', focal_source, event['lead_min'],
           rule='forecast lead in minutes for the archived focal issue')
    line, value = match('pace.py', r'^\s*corr\s*=\s*([\d.]+)\s*$')
    constant('InitialCorr', D(value), 'pace.py', line, format(D(value).normalize(), 'f'))
    floor_sources = []
    floors = []
    for filename, variable in [('benchmark.py', 'scale_kw'), ('analysis.py', 'norm')]:
        line, value = match(filename, rf'^\s*{variable}\s*=\s*max\(\s*([\d.]+),')
        floors.append(D(value))
        floor_sources.append(f'reference/{filename}:{line}')
    if floors[0] != floors[1]:
        raise ValueError('The German and Aalborg score normalization floors differ.')
    single('cScoreNormFloor', ' + '.join(floor_sources), floors[0], format(floors[0].normalize(), 'f'),
           'minimum historical scale in kW used to normalize the interval score in each utility')
    recorded_seeds = {int(row['seed']) for row in records(res/'focal-duration.csv')}
    if recorded_seeds != set(cfg.SEEDS) or recorded_seeds != set(data['model_seeds']):
        raise ValueError('The focal trace, archived seed configuration and study summary disagree.')
    single('vTraceSeeds', 'results/focal-duration.csv + proof-tests/original/pace.py:5',
           len(recorded_seeds), rule='distinct configured seeds in the focal trace')
    from shift_example import read_example
    shift = read_example(ROOT)
    sequence('vShiftWeights', shift['weights_source'], shift['weights'],
             rule='synthetic shift fixture, weight in newest-first order')
    level = shift['level']
    exact_level = D(level.numerator) / D(level.denominator)
    if Fraction(exact_level) != level:
        raise ValueError('Use a fractional display for a nonterminating synthetic level.')
    single('vShiftLevel', shift['level_source'], level, format(exact_level, 'f'),
           'exact level of the archived synthetic shift example')
    single('vShiftCount', shift['outcome_source'], shift['count'],
           rule='smallest qualifying subset size, verified against the archived kernel result')
    single('vShiftTime', shift['outcome_source'], shift['time'],
           rule='first qualifying prefix length, verified against the archived kernel result')
    initial_source='results/initial-moment-regimes.json'
    initial=jread(res/'initial-moment-regimes.json')
    for name,value,count in zip(('One','Two','Other'),initial['probabilities'],initial['cutoffs']):
        single('vMomentProb'+name,initial_source,value,fixed(value,4),'initial aggregate count stratum; difference of unrounded cumulative probabilities')
        single('vMomentK'+name,initial_source,count,rule='initial aggregate count, or first count in the residual stratum')
    single('vMomentACI',initial_source,initial['aci_count'],rule='fixed interior higher rank, floor(alpha*(m-1))+1')
    example=initial['historical_simulation']
    single('vRiskWindow',initial_source,example['window'],rule='published geometric VaR example window')
    single('vRiskTail',initial_source,example['upper_tail'],fixed(D(example['upper_tail'])*100,0),'upper-tail probability in percent')
    for name,decay,age in zip(('Slow','Fast'),example['decays'],example['last_selected_ages']):
        single('vRiskDecay'+name,initial_source,decay,rule='published geometric decay')
        single('vRiskAge'+name,initial_source,age,rule='last selected age by exact rational mass; independently checked in archived strict rule')
    single('vTimesVersion','reference/timesfm-release.json',jread(ref/'timesfm-release.json')['version'],
           rule='model version from the official card and the configuration at the archived workflow revision')
    locator_source='reference/delayed-feedback-equations.json'
    locators=jread(ROOT/locator_source)
    for key, field in [('vPhaseUpdate', 'phase_update'), ('vDelayedBound', 'coverage_bound')]:
        single(key, locator_source, locators[field]['number'], rule=locators[field]['description'])
    txt=r'''% Generated from saved records and checked study code.
% Identical color-stack node placement preserves line breaks in the audit copy.
\makeatletter
\ifdefined\AuditColours
\newcommand{\DataPiece}[2]{\pdfcolorstack 0 push {#1 rg #1 RG}#2\pdfcolorstack 0 pop\relax}
\else
\newcommand{\DataPiece}[2]{\pdfcolorstack 0 push {\current@color}#2\pdfcolorstack 0 pop\relax}
\fi
\makeatother
'''
    for key,value in macros.items():txt+=r'\newcommand{'+chr(92)+key+'}{'+str(value)+'}\n'
    (out/'results.tex').write_text(txt,encoding='utf-8',newline='\n')
    with (out/'value-origins.csv').open('w',newline='',encoding='utf-8') as h:
        w=csv.DictWriter(h,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--results',type=Path,required=True);p.add_argument('--extra',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();build(a.results,a.extra,a.out)
