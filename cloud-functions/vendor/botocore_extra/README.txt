Runtime fallback for botocore.docs, vendored from PyPI botocore==1.35.99 wheel (Apache-2.0 License).
Source: https://files.pythonhosted.org/ (botocore-1.35.99-py3-none-any.whl), package path botocore/docs/.
Stored under runtime_docs/ instead of docs/ so EdgeOne build pruning of directories named docs cannot remove it.
Files copied: all botocore/docs runtime Python modules (16 files) except translator.py, which is only for Sphinx documentation builds and would introduce unused docutils/sphinx dependencies.
At function startup cloud-functions/[[default]].py temporarily materializes runtime_docs as <tmp>/botocore/docs and injects it only if the installed botocore package lacks docs.
See botocore LICENSE: https://github.com/boto/botocore/blob/1.35.99/LICENSE.txt
