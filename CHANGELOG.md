# Changelog

## [Unreleased]

### Added
- `PointStyle(color_by_residual=True)`: in fit plots every point is colored by its normalized residual
  `(y - f(x)) / sigma` (linear by default, `residual_log=True` for a log scale; clipped to `residual_vmin` ... `residual_vmax`, default: the largest
  `|r|`; triangle up/down for the sign; colormap `residual_cmap`). New: `pemlab.fit.normalized_residuals`

### Changed
- `pemlab_instruments`: saved files get date and time in the name (`hp.csv` becomes
  `hp_2026-11-10_14-30-05.csv`), so a repeated measurement never overwrites an earlier file
  (`MeasurementLog.save`, `save=` of the sweeps, `Oscilloscope.screenshot`, `LivePlot.save`; a counter is added if the
  name exists). `timestamp=False` keeps the name as given; the real path is the return value of
  `save` / `screenshot` and `sweep.save_path`. New: `timestamped_path`
- The measurement code is its own package, `pemlab-instruments` (folder `instruments/`, import
  `pemlab_instruments`, Python 3.8 or newer, no dependency on pemlab). `pemlab.instruments` and the
  `instruments` extra are gone; `LivePlot` takes a `LiveStyle` instead of `PointStyle`/`LayoutStyle`;
  `fit_exponential` is `pemlab.fit.fit_exponential`
- `add_column`, `replace_column` and `add_uncertainty` take a function (lambda or def, numpy allowed)
  as well as a formula text; the report shows the expression of a single-expression function
- `Project(..., raw_data_folder=...)`: `tables_from_folder` is now `create_latex_tables_from_raw_data()`,
  it includes subfolders and the .tex files get the folder structure of the csv files
  (`build/tables/<subfolder>/<name>.tex`); `column_names_from_folder` is now `find_columns()`
- Plots are drawn when they are written; figures are closed afterwards
- Documentation in two parts, examples are workflow notebooks

### Added
- `pemlab_instruments`: `Sweep.wait_for_input(prompt)` waits for a key (in the plot window with a
  `LivePlot`, else Enter in the console), Ctrl+C ends the measurement; `LivePlot.is_open()`
- `Project.propagate(name, formula, result, show, **parameters)` and `pemlab.propagate`: Gaussian
  error propagation of a single value. Every parameter is a keyword argument named like the
  function argument, `R=(value, uncertainty, name)` (a number alone is exact). Only parameters
  with an uncertainty are propagated, the result is printed (with the share of every parameter), returned as `PropagationResult` and written
  to `build/propagations/<name>/<name>.tex` (parameters, result as `\SI{... +- ...}{unit}`, with
  `show=True` also formula, partial derivatives and contributions)
- `add_uncertainty`: an uncertainty in `sigmas` can be a function of the columns (e.g. the accuracy
  of a multimeter from the reading)
- Fits can include the uncertainty of x: `make_PlotData(x, y, y_sigma, x_sigma)`, effective variance method
  (optional, x error bars are drawn too)
- `Analysis.make_PlotData(..., x_range=(low, high), y_range=(low, high))` selects the points of a plot or
  fit by intervals (`None` = open side)
- `Analysis.make_regression(..., x_range=, y_range=)` and `Analysis.regression(...)` fit only the points in
  the range while the plot shows all points; the curve covers the fitted range and the report names
  the number of fitted points
- `Project.Visualize(name)`: any number of data sets, fits (`Analysis.make_regression`) and functions
  in one plot

### Added
- `pemlab.instruments`: `Sweep`, `LinSweep`, `LogSweep`, `Timed` (measure inside a `with` block,
  Ctrl+C ends cleanly, csv written row by row), `LivePlot` (updated during the measurement, same
  `PointStyle`/`LayoutStyle`) and `AFG1022` (Tektronix function generator)
- Project skeleton (src layout, pyproject.toml, MIT license)
- `Project`: one build folder for everything, `build()` rebuilds it from scratch
- `EditCsv`: add, replace and round columns from formulas; every calculation is recorded
- Analytic Gaussian error propagation (`add_uncertainty`) with LaTeX output of the formulas
- `Analysis`: `plot_data` and `regression` (least squares with uncertainties and chi-squared)
- Tables and plots as LaTeX floats that include their calculations
- `show=True` for `add_column`, `replace_column` and `add_uncertainty`: list a calculation under
  "Calculations" in the report (default: not listed)
- `NumberStyle`: how numbers are shown (decimals of table cells, digits of uncertainties, switch
  to `1e-3` notation below `sci_below` and from `sci_above`). Only the display is rounded, the
  csv keeps all digits. `numbers=` of `Project`, `edit_csv`, `table`, `tables_from_folder`,
  `add_column`, `replace_column`, `add_uncertainty`, `regression` and `mean`
- Formulas of `add_column` etc. use the column names as variables (`"U * I"` for the columns
  `U [V]` and `I [A]`); `U="..."` is only needed for another name
- `EditCsv.set_column`: a column from your own values (e.g. fit results) that the table shows
  with `numbers` like a computed column
- Regression formulas with a math column on the x axis (`\frac{1}{R_x}`) are shown correctly
- `Analysis.mean`: mean (optionally weighted) with standard deviation, uncertainty of the mean
  and deviation from a reference value, also as a LaTeX table
- `Project.column_names_from_folder`: prints a Python variable for every CSV column
- `pemlab.instruments` (extra `pemlab[instruments]`): `find_instruments` prints the code to open every
  connected VISA instrument, DMM measurements (`measure_voltage`, `measure_current`,
  `measure_resistance`, Pt100 temperature), `PowerSupply`, `FunctionGenerator`, `Oscilloscope`,
  `MeasurementLog` (csv for `lab.edit_csv`) and `measure_series`
- `measure_timeseries` (time column with the real times), `Oscilloscope.stop/run/single/stopped`,
  `FunctionGenerator.output()`, signal helpers `edge_times`, `edge_duration` and `find_peak`,
  and `fit_exponential` for charging and discharging curves
- `PointStyle`, `FitStyle` and `LayoutStyle`: look of the plots (points and error bars, fit
  curve, axes and layout) for one plot (`points=`, `fit=`, `layout=` of `plot_data` and
  `regression`) or for a whole project (`Project(..., points=..., layout=...)`); the default
  markers are smaller than before
- Sphinx documentation (Furo theme) with a tutorial notebook, deployed to GitHub Pages

### Removed
- `Table`, `LinearFit` and `FitPlot` of the first skeleton (replaced by the classes above)
