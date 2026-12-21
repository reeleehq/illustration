# illustration.text

Small text helpers shared by the video-retrieval modules (words of a text, overlap with a query).

### Functions

| [`word_overlap`](#illustration.text.word_overlap)(query, text)   | The share of the query's words that `text` has, 0 to 1.   |
|------------------------------------------------------------------------------|-----------------------------------------------------------|

### illustration.text.word_overlap(query, text)

The share of the query’s words that `text` has, 0 to 1.

```pycon
>>> word_overlap("red kite flying", "A red kite over the hill"), word_overlap("", "x")
(0.6666666666666666, 0.0)
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)
