import pandas as pd
P = pd.read_pickle("a4_preds.pkl")
P["live a100"].rename("s_hat").to_frame().to_parquet("a4_s_hourly.parquet"); print("saved")
