"""Generate supplementary synthetic test results and a source row for each printed result."""
import argparse
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from supplement_provenance import tagged_value, write_origins
from supplement_values import build as build_derived_tables

def build(test_file, regime_file, out, tables=None):
    if tables is None:
        tables = Path(__file__).resolve().parents[1]/'results'
    tests=json.loads(test_file.read_text(encoding='utf-8'))
    regimes=json.loads(regime_file.read_text(encoding='utf-8'))
    out.mkdir(parents=True,exist_ok=True)
    rows=[]
    macros=[]
    def value(locator,raw,precision=None):
        if precision is None:
            display=f'{raw:,}' if isinstance(raw,int) else str(raw)
        else:
            ratio=Fraction(str(raw))
            display=format(Decimal(ratio.numerator)/Decimal(ratio.denominator),f'.{precision}f')
        source='results/initial-moment-regimes.json' if locator.startswith('initial') else 'proof-tests/distributional-results.json'
        calculation = 'direct from generated record' if precision is None else f'rounded once to {precision} decimal places'
        return tagged_value(rows, 1, locator, raw, source, calculation, display)
    def macro(name,body): macros.append('\\newcommand{\\'+name+'}{'+str(body)+'}')
    def case(name,body): macro(name,r' \\ '.join(body)+r' \\')
    def one(name,key,v,precision=None): macro(name,value(key,v,precision))
    for src,name in [('exact_checks','ExactMass'),('floating_checks','FloatingMass'),('near_boundary_skips','BoundarySkips'),('mismatches','Mismatches')]:
        one(name,'1a.'+src,tests['1a'][src])
    ts=[]
    for i,c in enumerate(tests['1b']):
        k=f'1b[{i}].'
        fields=[value(k+'decay',c['decay'],2),value(k+'K',c['K']),value(k+'N_K',c['N_K']),
                value(k+'probability_at_10.computed',c['probability_at_10']['computed'],8),value(k+'simulation.empirical',c['simulation']['empirical'],6)]
        ts.append(' & '.join(fields))
    case('TailTestRows',ts)
    one('ParetoDraws','1b[0].simulation.draws',tests['1b'][0]['simulation']['draws'])
    one('MonteCarloSigma','sampling_tolerance_sigma',tests['sampling_tolerance_sigma'])
    macro('TailRatioList',', '.join(value(f'1b[0].ratio_checks[{i}]',r['computed'],6) for i,r in enumerate(tests['1b'][0]['ratio_checks'])))
    def testtable(name,src,fields):
        xs=[]
        for i,r in enumerate(tests[src]['thresholds']):
            xs.append(' & '.join(value(f'{src}.thresholds[{i}].{k}',r[k],prec) for k,prec in fields))
        case(name,xs)
    testtable('AggregateRows','1c_aggregate',[('x',1),('lower',6),('empirical',6),('upper',6)])
    testtable('DependenceRows','1d',[('x',1),('empirical',6),('upper',6)])
    aci=tests['1c_aci']
    for name,loc,raw,prec in [('ACIRank','rank',aci['rank'],None),('ACICount','K',aci['K'],None),('ACIDraws','simulation.draws',aci['simulation']['draws'],None),('ACIExact','simulation.theoretical',aci['simulation']['theoretical'],6),('ACIObserved','simulation.empirical',aci['simulation']['empirical'],6)]:
        one(name,'1c_aci.'+loc,raw,prec)
    for name,key,prec in [('FrequencySize','length',None),('FrequencyExact','probability',6),('FrequencyObserved','empirical',6)]:
        one(name,'1e.'+key,tests['1e'][key],prec)
    for name,key in [('ProfileTrials','profiles'),('MonotoneTrials','monotone_equalities'),('StrictTrials','strict_inequalities')]:
        one(name,'1f.'+key,tests['1f'][key])
    for name,key in [('SharpProb','exact_sharp_probability'),('SharpMarginal','each_marginal')]:
        one(name,'1d.'+key,tests['1d'][key])
    one('DependentDraws','1d.draws',tests['1d']['draws'])
    fixture=tests['pareto_fixture']
    for n,k,digits in [('TestIndex','tail_index',1),('TestWindow','window',None),('TestCutoff','threshold',None),('TestLevel','study_level',1)]:
        one(n,'pareto_fixture.'+k,fixture[k],digits)
    macro('RatioSteps',', '.join(value('1b[0].tail_ratios_exact marginal probability '+str(i),u,len(str(Fraction(u).denominator))-1)
                                 for i,u in enumerate(tests['1b'][0]['tail_ratios_exact'])))
    for n,k,digits in [('TestBuffer','buffer_length',None),('TestAlpha','alpha',1),('TestACICutoff','threshold',0)]:
        one(n,'1c_aci.'+k,aci[k],digits)
    for n,k,digits in [('DepWindow','window',None),('DepDecay','age_decay',1),('DepCorr','latent_normal_correlation',1)]:
        one(n,'1d.'+k,tests['1d'][k],digits)
    tuples=[]
    for i,profile in enumerate(tests['1c_aggregate']['profiles']):
        parts=[value(f'1c_aggregate.profiles[{i}][{j}]',v,None if j==0 else 2) for j,v in enumerate(profile)]
        tuples.append('('+', '.join(parts)+')')
    macro('TestAggregateProfiles',', '.join(tuples))
    for name,ix in [('SingleProb',0),('DoubleProb',1),('OtherProb',2)]:
        one(name,'initial.probabilities['+str(ix)+']',regimes['probabilities'][ix],8)
    header=r'''% Generated by code/distributional_supplement.py
\ifdefined\AuditColours
\newcommand{\EvidencePiece}[2]{\pdfcolorstack 0 push {#1 rg #1 RG}#2\pdfcolorstack 0 pop\relax}
\else
\newcommand{\EvidencePiece}[2]{\pdfcolorstack 0 push {0 g 0 G}#2\pdfcolorstack 0 pop\relax}
\fi
'''
    (out/'results.tex').write_text(header+'\n'.join(macros)+'\n',encoding='utf-8', newline='\n')
    derived_rows = build_derived_tables(tables, out)
    write_origins(out/'value-origins.csv', rows + derived_rows)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--tests',type=Path,required=True)
    ap.add_argument('--regimes',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--tables', type=Path, default=Path(__file__).resolve().parents[1]/'results',
                    help='Saved comparison tables and exact synthetic results')
    args=ap.parse_args()
    build(args.tests,args.regimes,args.out,args.tables)
