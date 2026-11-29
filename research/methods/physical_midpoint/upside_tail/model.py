"""Forecast the probability and excess severity of an upward settlement surprise at the gate."""
import hashlib,json,pickle,sqlite3
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier,HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from scipy.special import logit
from threadpoolctl import threadpool_limits
HERE=Path(__file__).resolve().parent
DATA=Path('/private/tmp/sfh-thermal-gate')
STATE=Path.home()/'.local/state/sfhackathon/live/ledger.sqlite3'
TECH=['wind','solar','load']
CORE=['da','util','physical_spread','load','wind','solar','th']
REV=[f'rev_{t}_{a}' for t in ['load','wind','solar','da_res'] for a in ['1_9','1_17']]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def forecast_file(ds):
    p=DATA/'v5/forward'/f'forecast-{ds}.parquet'
    if p.exists():
        r=json.loads((p.parent/f'{ds}.json').read_bytes())
        if digest(p)!=r['forecast_sha256'] or pd.Timestamp(r['server_after_book'])>=pd.Timestamp(r['deadline']):raise ValueError('Unverified V5 original')
        return p
    return DATA/'v5/retrospective'/f'{ds}.parquet'

def features(ds):
    day=pd.Timestamp(ds,tz='UTC');idx=pd.date_range(day,periods=24,freq='h');v=pd.read_parquet(forecast_file(ds)).loc[idx]
    cols=[f'{t}_forecaster_{i}' for t in TECH for i in range(1,5)]+['wind_installed_mw','solar_installed_mw','thermal_announced_mw','gas','coal','co2']+REV
    wx=pd.read_parquet(DATA/'gate-inputs'/f'hourly-{ds}.parquet',columns=cols).loc[idx]
    z=v[CORE].copy();z['hour_sin']=np.sin(idx.hour*2*np.pi/24);z['hour_cos']=np.cos(idx.hour*2*np.pi/24)
    z['year_sin']=np.sin(idx.dayofyear*2*np.pi/365);z['year_cos']=np.cos(idx.dayofyear*2*np.pi/365)
    for t in TECH:
        a=wx[[f'{t}_forecaster_{i}' for i in range(1,5)]];den=wx[f'{t}_installed_mw'] if t!='load' else a.mean(axis=1).clip(1)
        z[t+'_level']=a.mean(axis=1)/den;z[t+'_range']=(a.max(axis=1)-a.min(axis=1))/den;z[t+'_low_gap']=(a.iloc[:,0]-a.min(axis=1))/den
    for c in ['gas','coal','co2','thermal_announced_mw']+REV:z[c]=wx[c]
    z['util_day_mean']=z.util.mean();z['util_delta']=z.util-z.util.shift(3).fillna(z.util.iloc[0]);z['da_relative']=z.da-z.da.median()
    return z

def prior_baseline(residual,day,fallback):
    """Estimate local-season block incidence and mean excess from 30 earlier complete released dates."""
    first=day-pd.Timedelta(days=33);end=day-pd.Timedelta(days=3);r=residual[(residual.index>=first)&(residual.index<end)].dropna()
    count=r.groupby(r.index.normalize()).size();r=r[r.index.normalize().isin(count[count==24].index)]
    out=[]
    for b in range(4):
        a=r[r.index.hour//6==b];f=fallback[b];q=a[a>40]-40
        out.append(((sum(a>40)+6*f[0])/(len(a)+6),(q.sum()+3*f[1])/(len(q)+3)))
    return np.array(out)

def fit():
    frames=[]
    for d in pd.date_range('2025-06-04','2025-11-20'):
        ds=str(d.date());p=forecast_file(ds)
        if p.exists():frames.append(features(ds))
    x=pd.concat(frames).sort_index()
    with sqlite3.connect(STATE.as_uri()+'?mode=ro',uri=True) as db:
        o=pd.read_sql("select delivery_utc,settlement from live_market where realised_available=1 and voided_by is null",db)
    o.index=pd.to_datetime(o.delivery_utc,utc=True);r=(o.settlement.reindex(x.index)-(x.da+x.physical_spread))
    cnt=r.dropna().groupby(r.dropna().index.normalize()).size();x=x[x.index.normalize().isin(cnt[cnt==24].index)];r=r.reindex(x.index)
    tr=x.index<='2025-08-28 23:00:00+00:00';cal=(x.index>='2025-09-01')&(x.index<'2025-09-28');cfg=dict(max_leaf_nodes=7,min_samples_leaf=48,max_iter=65,learning_rate=.055,l2_regularization=2,early_stopping=False,random_state=614)
    classifier=HistGradientBoostingClassifier(**cfg).fit(x[tr],r[tr]>40)
    win=tr&(r>40);severity=HistGradientBoostingRegressor(**cfg).fit(x[win],np.log1p(r[win]-40))
    raw=classifier.predict_proba(x[cal])[:,1];iso=LogisticRegression(C=1.).fit(logit(raw.clip(.0001,.9999)).reshape(-1,1),r[cal]>40)
    k=cal&(r>40);severity_multiplier=(r[k]-40).mean()/np.expm1(severity.predict(x[k])).mean()
    fallback={}
    for h in range(4):
        v=r[tr&(r.index.hour//6==h)];p=v[v>40]-40;fallback[h]=(float((v>40).mean()),float(p.mean()))
    model=(classifier,severity,iso,severity_multiplier,fallback)
    f=HERE/'model.pkl';f.write_bytes(pickle.dumps(model));r.to_frame('residual').to_parquet(HERE/'past-labels.parquet')
    print('train/cal positives',tr.sum(),sum(r[tr]>40),cal.sum(),sum(r[cal]>40),'model',digest(f),flush=True)
    meta=dict(train_rows=int(tr.sum()),calibration_rows=int(cal.sum()),model_sha256=digest(f),labels_sha256=digest(HERE/'past-labels.parquet'),features=list(x.columns));(HERE/'fit.json').write_text(json.dumps(meta,indent=2))
    parts=[]
    for day,g in x.groupby(x.index.normalize()):
        z=predict(day,g,model,r);z['residual']=r.loc[g.index];parts.append(z)
    pd.concat(parts).to_parquet(HERE/'probabilities.parquet')
    return model

def predict(day,g,model,labels):
    clf,sv,pl,mult,fb=model;raw=clf.predict_proba(g)[:,1];pr=pl.predict_proba(logit(raw.clip(.0001,.9999)).reshape(-1,1))[:,1]
    sev=np.maximum(0,np.expm1(sv.predict(g))*mult);base=prior_baseline(labels,day,fb)[g.index.hour//6]
    z=pd.DataFrame(dict(p=pr,severity=sev,base_p=base[:,0],base_severity=base[:,1],physical=g.physical_spread,da=g.da),index=g.index)
    z['uplift']=z.p*z.severity;qualified=z.p.ge(.30)&z.p.ge(z.base_p+.10)&z.uplift.ge(10)
    z['selected']=qualified&z.uplift.where(qualified).rank(method='first',ascending=False).le(3)
    return z
if __name__=='__main__':
    with threadpool_limits(limits=1):fit()
