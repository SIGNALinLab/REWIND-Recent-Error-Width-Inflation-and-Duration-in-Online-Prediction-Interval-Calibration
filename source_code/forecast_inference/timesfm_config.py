from forecast_settings import ROOT

REVISION='43046b85ec22d584a13f8098c2ed39c889e129c2'

SOURCE_COMMIT='918df02c9d366b2145bc5876135fa2131d3ed2a6'

MODEL_SHA='a7592b0a8432baee54483254e5647856911ce69e09d09a9bb65904b2d98f17da'

Q=[.1,.2,.3,.4,.5,.6,.7,.8,.9]

PROTOCOL=dict(model='google/timesfm-3.0-pytorch',predict_options=dict(return_quantiles=True,
 use_symmetric_averaging=True,make_positive=True,sort_quantiles=True,use_znorm=False,padding_mode='none',univariate=False))
