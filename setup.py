"""Only the compiled part (everything else is in pyproject.toml): the router's inner loop. Without a C compiler the install goes on and the Python search is used:
the same drawings, much slower on a large project."""
from setuptools import Extension, setup

setup(ext_modules=[Extension("schemagen.drawing._route", ["schemagen/drawing/_route.c"], py_limited_api=True, optional=True)])
