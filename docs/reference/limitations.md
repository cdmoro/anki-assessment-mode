# Compatibility and limitations

Assessment Mode is an independent Anki Desktop add-on. It does not run in AnkiMobile, AnkiDroid or the AnkiWeb reviewer.

## Notes and rendering

Qt renders field HTML and local images with its native palette. Anki audio tags use the native audio player: prompt audio plays when a question is shown, recall answer audio plays when revealed, and visible audio can be replayed individually.

- Compatibility is based on a note’s fields, not the name of its note type or the add-on that created it. Familiar field structures are recognized automatically; other field-based note types require confirmation or mapping.
- Each note contributes at most one question, even if it has more than one card.
- Cloze and Image Occlusion are not currently supported.
- The original card template, advanced CSS and JavaScript are not executed. Local images and Anki audio in mapped fields are supported.
- Generated multiple choice is experimental; its quality depends on the selected question bank.

## Display

The exam window centers its content at a maximum width of 900 logical pixels and adapts to narrower windows. Short open questions and revealed answers are centered; longer or structured text remains left-aligned for readability.

The add-on supports light and dark appearance and configurable accent colours.

## Tested environment

The development and release screenshots have been verified with Anki Desktop 26.09.5 on macOS. Other desktop environments and Anki versions may work but have not been exhaustively verified.
