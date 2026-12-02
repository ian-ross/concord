from datetime import datetime

import pandas as pd
import s3fs


def tstr(dt: datetime, suffix: str | None = None) -> str:
    s = dt.strftime('%Y%m%dT%H%M%SZ')
    if suffix is not None:
        s += f'.{suffix}'
    return s


def round_time(dt: datetime, rounding: str) -> datetime:
    return pd.Timestamp(dt).round(rounding).to_pydatetime() # type: ignore


s3 = s3fs.S3FileSystem(anon=True)
