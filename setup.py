"""Only the compiled part (everything else is in pyproject.toml): the router's inner loop. Without a C compiler the install goes on and the Python search is used:
the same drawings, much slower on a large project."""
from setuptools import Extension, setup

setup(ext_modules=[Extension("schemagen.drawing._route", ["schemagen/drawing/_route.c"], py_limited_api=True, optional=True)],
      options={"bdist_wheel": {"py_limited_api": "cp310"}})        # one wheel per platform for every Python from 3.10
