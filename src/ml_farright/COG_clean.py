import os 
import pandas as pd

# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------

COG_2022_raw = os.path.join( os.getcwd(), "data", "raw_data", "commune_2022.csv") #raw data
COG_2022_clean = os.path.join( os.getcwd(), "data", "clean_data", "COG_2022_INSEE.parquet") #clean data

# -----------------------------------------------------------------------------
# 1. Load the data
# -----------------------------------------------------------------------------
df = pd.read_csv(COG_2022_raw, dtype=str)
df = df[["TYPECOM", "COM", "REG", "DEP", "ARR", "COMPARENT", "LIBELLE"]].copy() #keep only the columns we need
#print(df.head())


# -----------------------------------------------------------------------------
# 2. Save clean date
# -----------------------------------------------------------------------------
df.to_parquet(COG_2022_clean, index=False)

