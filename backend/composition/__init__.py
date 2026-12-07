"""Composition layer (SPE): the ONLY place concrete adapters are wired.

Do not import app_factory from this package init — keep the dependency graph
one-way: composition -> interfaces/infrastructure/core.
"""
