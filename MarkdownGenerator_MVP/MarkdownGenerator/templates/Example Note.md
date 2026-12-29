---
title: "{{ title }}"
created: "{{ date }}"
tags:
  - note
---

# {{ title }}

## Overview
{{ overview }}

## Details
{{ details }}

## Related notes
{% for item in related.split(",") if item.strip() %}
- [[{{ item.strip() }}]]
{% endfor %}
