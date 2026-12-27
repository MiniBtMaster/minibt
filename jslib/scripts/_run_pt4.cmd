@echo off
cd /d C:\Users\86137\Desktop\pylightcharts
del _pt2.log _pt3.log >nul 2>&1
python -m pytest tests -q --tb=no -p no:cacheprovider -n 4 > _pt4.log 2>&1
