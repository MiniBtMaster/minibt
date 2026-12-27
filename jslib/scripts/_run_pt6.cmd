@echo off
cd /d C:\Users\86137\Desktop\pylightcharts
python -m pytest tests -q --tb=no -p no:cacheprovider -n 3 -rf > _pt6.log 2>&1
