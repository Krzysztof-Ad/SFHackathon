"""Fit bounded public-return exposure equivalents with two gate-known hourly features."""
from pathlib import Path
import numpy as np,pandas as pd
from scipy.optimize import minimize,LinearConstraint,Bounds
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
from prepare import HERE,BLOCK,EXTRA,TEAM,load_gate

def fit(f,team,gate):
    cols=BLOCK+EXTRA if gate else BLOCK
    a=f[cols].to_numpy();m=a.mean(axis=0);scale=a.std(axis=0);X=(a-m)/scale;y=(f[team]/f.n).to_numpy();mu=y.mean();y=y-mu
    # Same unit ridge used in the original block fit, with four times the shrinkage on feature increments.
    penalty=np.r_[np.ones(4),[4,4] if gate else []]
    solution=np.linalg.solve(X.T@X+np.diag(penalty),X.T@y)
    rows=[]
    for i in range(4):
        for p in [-1,1]:
            for d in [-1,1]:
                r=np.zeros(len(cols));r[i]=1
                if gate:r[4:]=[p,d]
                rows.append(r/scale)
    C=np.array(rows);lower=np.r_[[-60]*4,[-15,-15] if gate else []]*scale;upper=-lower
    if (np.abs(C@solution)>60).any() or (solution<lower).any() or (solution>upper).any():
        cost_scale=max(1.,(y@y)/len(y))
        def obj(t):
            v=X@t-y;return ((v@v+np.sum(penalty*t*t))/cost_scale,2*(X.T@v+penalty*t)/cost_scale)
        sol=minimize(obj,np.zeros(len(cols)),jac=True,method='SLSQP',constraints=[LinearConstraint(C,-60,60)],bounds=Bounds(lower,upper),options={'ftol':1e-13,'maxiter':1000})
        if not sol.success:raise ValueError(sol.message)
        solution=sol.x
    beta=solution/scale
    return float(mu-beta@m),beta,cols


def run():
    x=pd.read_csv(HERE/'windows.csv',index_col='end');x.index=pd.to_datetime(x.index,utc=True)
    train=x[x.index<'2025-10-01'];test=x[x.index>='2025-10-01'];assert len(train)==25
    co=[];score=[];out=[]
    for team in TEAM:
        for included in [False,True]:
            inter,b,columns=fit(train,team,included);name='features' if included else 'blocks';co.append(dict(team=team,model=name,cash_intercept=inter,**dict(zip(columns,b))))
            y=test[team]/test.n;pred=inter+test[columns].to_numpy()@b
            for t,a,h in zip(test.index,y,pred):out.append(dict(end=t,team=team,model=name,actual=a,pred=h))
            for ds,start,end in [('first16','2025-10-01','2025-10-17'),('full','2025-10-01','2030-01-01'),('following','2025-10-17','2030-01-01')]:
                mask=(test.index>=start)&(test.index<end)
                if not mask.any():continue
                a=y[mask];h=pred[mask]
                score.append(dict(team=team,model=name,period=ds,days=len(a),mae=mean_absolute_error(a,h),rmse=mean_squared_error(a,h)**.5,r2=r2_score(a,h),sign=(np.sign(a)==np.sign(h)).sum(),corr=np.corrcoef(a,h)[0,1]))
    c=pd.DataFrame(co);c.to_csv(HERE/'coefficients.csv',index=False);s=pd.DataFrame(score);s.to_csv(HERE/'metrics.csv',index=False);pd.DataFrame(out).to_csv(HERE/'predictions.csv',index=False)
    print(c.round(2).to_string(index=False));print(s[s.period.eq('full')][['team','model','days','mae','rmse','r2','sign']].round(2).to_string(index=False))
    return c


def current(ds, co):
    h,r=load_gate(ds)
    pred=pd.DataFrame(index=h.index)
    for _,row in co[co.model.eq('features')].iterrows():pred[row.team]=h[BLOCK+EXTRA].to_numpy()@row[BLOCK+EXTRA].to_numpy(float)
    pred.to_csv(HERE/f'gate-{ds}.csv');print('as of',ds,'bounds',pred.min().min(),pred.max().max(),'mean',pred.mean().round().to_dict())

if __name__=='__main__':
    import sys
    c=run()
    if len(sys.argv)>1:current(sys.argv[1],c)
