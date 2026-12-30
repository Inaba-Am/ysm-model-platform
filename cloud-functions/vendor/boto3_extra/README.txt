Runtime fallback for boto3.docs, vendored from PyPI boto3==1.35.99 wheel (Apache-2.0 License).
Source: https://files.pythonhosted.org/ (boto3-1.35.99-py3-none-any.whl), package path boto3/docs/.
Stored under runtime_docs/ instead of docs/ so EdgeOne build pruning of directories named docs cannot remove it.
Files copied: all boto3/docs runtime Python modules (13 files).
At function startup cloud-functions/[[default]].py temporarily materializes runtime_docs as <tmp>/boto3/docs and injects it only if the installed boto3 package lacks docs.
See boto3 LICENSE: https://github.com/boto/boto3/blob/1.35.99/LICENSE.txt
