from pathlib import Path
import pandas as pd,numpy as np
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
p=Path(__file__).resolve().parent;z=pd.read_csv(p/'field-block-features.csv',index_col='end');cols=['00_05','06_11','12_17','18_23'];pred=pd.read_csv(p/'field-block-predictions.csv');names=['aLLMighty aLLMonds','gex','Els Quantre Fantàstics'];train=z[z.index<'2025-10-01'];test=z[z.index>='2025-10-01'];rng=np.random.default_rng(3269);out=[]
def coef(q,team):
 a=make_pipeline(StandardScaler(),Ridge(alpha=1.0));a.fit(q[cols],q[team]/q.n);return a.steps[1][1].coef_/a.steps[0][1].scale_
for t in names:
 m=pred[pred.team.eq(t)].pivot(index='end',columns='model',values='pred');v=pred[pred.team.eq(t)&pred.model.eq(1)].set_index('end').actual;m['delta']=(m[1]-v).abs()-(m[4]-v).abs()
 n=len(m);b=rng.integers(n,size=(6000,(n+2)//3));idx=((b[:,:,None]+np.arange(3))%n).reshape(6000,-1)[:,:n];boot=m.delta.to_numpy()[idx].mean(axis=1)
 omit=np.vstack([coef(train.drop(key),t) for key in train.index]);refit=coef(test,t)
 print(t,'Oct-refit',np.round(refit,1),'train jackknife min/max',np.round(omit.min(axis=0),1),np.round(omit.max(axis=0),1),'test MAE gain 95% circ3-bootstrap',np.round(np.quantile(boot,[.025,.975])),'wins',sum(m.delta>0))
 out.append(dict(team=t,oct_refit=list(refit),train_jackknife_min=list(omit.min(axis=0)),train_jackknife_max=list(omit.max(axis=0)),test_mae_gain_low=np.quantile(boot,.025),test_mae_gain_high=np.quantile(boot,.975),blocks_beat_uniform_abs_days=int((m.delta>0).sum()),n_test=n))
pd.DataFrame(out).to_csv(p/'field-block-uncertainty.csv',index=False)
