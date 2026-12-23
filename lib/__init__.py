"""Shared plumbing for stacks.py and every <stack>/bootstrap.py.

Modules are plain function libraries; the repo root must be on sys.path
(bootstrap.py files add it themselves, stacks.py is in the root already).
No circular imports: nothing in lib imports stacks or a stack module.
"""
