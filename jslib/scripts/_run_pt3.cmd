@echo off
cd /d C:\Users\86137\Desktop\pylightcharts
python -m pytest tests -q --tb=no -p no:cacheprovider -m "not ui and not slow and not data" > _pt3.log 2>&1
