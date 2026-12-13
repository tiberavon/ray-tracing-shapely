# Validation

Each release is validated before it is published: a set of tests that check designed optics against
the book or the standard they come from, each within a stated tolerance, and documentation
notebooks that show a capability and assert what they show. The pages below are the outputs of that
run for this release, stored as it ran, not executed again for the documentation.

To repeat it on your own machine:

```bash
pip install "ray-tracing-shapely[validation]"
python -m ray_tracing_shapely.validate
```

It runs the same tests and notebooks, and writes the same report to `./validation_report/`.

```{toctree}
:maxdepth: 1

report
notebooks/etendue_of_a_sheet_of_rays
```
