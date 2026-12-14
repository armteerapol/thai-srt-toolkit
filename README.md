# Thai SRT Toolkit — transcript segment converter

A small, local Python command-line utility extracted from an existing Thai subtitle workflow. Converts already timestamped transcript segments into UTF-8 SubRip (.srt) captions. It does not perform speech recognition, download media, or generate timestamps from audio.

## Requirements

Python 3.10+; standard library only. No API key, model download, or network service is required by this converter.

## Usage

```sh
python segments_to_srt.py examples/segments.json --output example.srt
python segments_to_srt.py transcript.csv --output transcript.srt --max-chars 30
```

Input: JSON arrays of segment objects, or objects with `segments` or `chunks` arrays; CSV/TSV tables with `start,end,text` columns. Times are in seconds. Use UTF-8.

```json
{"segments": [{"start": 0, "end": 2, "text": "สวัสดีครับ"}]}
```

The existing converter sorts segments, optionally groups word-level inputs, merges short segments and writes numbered SRT cues. `--max-chars` is an approximate wrapping target, not a strict character limit. The current implementation can produce two lines, may leave long unspaced Thai phrases intact, and can change overlapping timings. It does not guarantee Thai word segmentation, exact timing preservation, or one-line captions of at most 30 characters. Use only on timestamped input and review output before production. True newline-delimited JSON is not supported. The `--language` option is currently only a hint.

## Smoke tests

```sh
python -m unittest discover -s tests -v
```

## Project status

Initial open-source release candidate. The original converter is unchanged. Private system integration notes, machine-specific paths and media files are excluded. No claim of public adoption or third-party validation is made.

## License

MIT. See [LICENSE](LICENSE).
