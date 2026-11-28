"""Infer constant block-MW equivalents of public team P&L using matched settlement windows."""
from pathlib import Path
import sqlite3,json
import pandas as pd,numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import mean_squared_error,mean_absolute_error,r2_score
p=Path(__file__).resolve().parent
x=pd.read_csv(p/'field-block-features.csv',index_col='end')
x.index=pd.to_datetime(x.index,utc=True)
cols=['00_05','06_11','12_17','18_23']
leader='aLLMighty aLLMonds'
names=[leader,'2Good2BeTrue','Els Quantre Fantàstics','gex']
split=pd.Timestamp('2025-10-01T12Z');train=x[x.index<split];test=x[x.index>=split];out=[];est=[]
for team_name in names:
 for variables in [['all'],cols]:
  model=make_pipeline(StandardScaler(),Ridge(alpha=1.0))
  model.fit(train[variables],train[team_name]/train.n)
  pred=model.predict(test[variables]);actual=test[team_name]/test.n;scaler,reg=model.steps[0][1],model.steps[1][1];coef=reg.coef_/scaler.scale_;inter=reg.intercept_-(coef*scaler.mean_).sum()
  c=dict(team=team_name,model=len(variables),n_train=len(train),n_test=len(test),train_first=str(train.index.min()),test_last=str(test.index.max()),base_per_day=inter,coef=list(np.round(coef,2)),rmse=float(mean_squared_error(actual,pred)**.5),mae=mean_absolute_error(actual,pred),r2=r2_score(actual,pred),sign=(np.sign(actual)==np.sign(pred)).mean(),corr=np.corrcoef(pred,actual)[0,1])
  est.append(c);print(team_name,len(variables),'coef',np.round(coef,1),'base',round(inter),'RMSE/MAE/R2/sign/corr',np.round([c['rmse'],c['mae'],c['r2'],c['sign'],c['corr']],2))
  for h,a,v in zip(test.index,actual,pred):out.append(dict(end=h,team=team_name,model=len(variables),actual=a,pred=v))
print('cut',len(train),len(test),train.index[[0,-1]], test.index[[0,-1]])
pd.DataFrame(est).to_csv(p/'field-block-models.csv',index=False);pd.DataFrame(out).to_csv(p/'field-block-predictions.csv',index=False)
print(x[[leader,'all']+cols].tail().round().to_string())
