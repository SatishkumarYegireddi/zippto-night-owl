"""Rebuild everything from the raw files:   python src/run_all.py"""
import experiment
import forecast
import habit
import pipeline
import reports

for step in (pipeline, experiment, habit, forecast, reports):
    print(f"\n=== {step.__name__} ===")
    step.main()
