from kaggle.api.kaggle_api_extended import KaggleApi
from pathlib import Path
import pandas as pd

api = KaggleApi()
api.authenticate()

dataset = "dillonmyrick/bike-store-sample-database"

download_path = Path(__file__).resolve().parent / "data"
download_path.mkdir(exist_ok=True)

api.dataset_download_files(
    dataset,
    path=str(download_path),
    unzip=True
)

print("Download successful!")

for file in download_path.rglob("*.csv"):

    df = pd.read_csv(file)

    print("\n" + "=" * 60)
    print("File:", file.name)
    print("Rows:", len(df))
    print("Columns:", df.columns.tolist())

    if file.stem.lower() in [
        "products", "brands", "categories", "stocks"
    ]:
        print(df.head(5).to_string(index=False))