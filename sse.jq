.body | split("\n")[] | select(startswith("data:")) | ltrimstr("data:") | fromjson | .delta.text // .delta.toolUse // empty
