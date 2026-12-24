# Voice

Talk with the Orchestrator: you say it, it is sent, and the answer is read to you. Two speech models on your
computer do both, in Turkish and English. What you say is written down on this computer and answers are read on
it: no sound and no word of it goes to a speech service.

## Before the first time

Press **Talk** beside the message box. Until the models are on your computer, a window opens that downloads them:

| Part | Model | To download | On disk |
|---|---|---|---|
| Reads aloud | Supertonic 3 (licence OpenRAIL-M) | 129 MB | 145 MB |
| Writes down what you say | Whisper turbo (licence MIT), with the Silero voice detector | 0.6 GB | 1.0 GB |

They come from GitHub (`k2-fsa/sherpa-onnx`), each file is checked, and they are kept in KOLONİ's own data folder.
**Cancel** stops a download; **Try again** starts it from the beginning. To read answers aloud only the first part
is needed, to dictate only the second. **Remove** takes a part off the disk: Settings › **Voice**.

A graphics card can do the writing down: [On the graphics card](#on-the-graphics-card).

The browser asks once whether the page may use the microphone. It gives it only to a page on this computer or
over https.

## Talk

**Talk** is in the message box's row, beside **Dictate**. While it is on:

- What you say goes to the Orchestrator as a message once you are quiet for a second and a half, marked **Spoken** in
  the chat. Till then your words stand in the line over the box, and what you add belongs to the same message. It is
  written down anew together with what you said before the pause, so the words in the line may still change. **Send**
  or Enter with nothing in the box sends it at once. Settings › **Voice** has a shorter and a longer wait.
- Where your words do not end a sentence as they were written down ("Now go online and"), it waits for four seconds.
  What was sent in mid-sentence all the same, the Orchestrator leaves unanswered: the chat says **Go on: waiting for the
  rest**, nothing is read, and its next answer covers both. That is the model's own judgement: now and then it answers half a sentence. If you had
  said it all, say so.
- While an answer is being made what you say goes into that work, as **Send now** does; where the Orchestrator asked
  you something, it is the answer. The question itself is not read aloud.
- The answer is read to you, as [Auto-read](#reading-answers-aloud) would, whether Auto-read is on or not.
- You may go on after your words were sent. An answer that is ready meanwhile does not begin to be read over you: the
  Orchestrator is told that you have not heard it, and its next answer covers both. The first stays in the chat to read.
- **Cut in** by talking: the reading stops once your words were heard twice alike, a second or two into them, and
  KOLONİ listens on. A word to stop said alone does it at once. Other words over in less than a second
  ("Evet") do not stop it, and are put into the box. The reading stands still as soon as a voice is heard
  over it, and goes on from there if it was a cough; not so where KOLONİ has heard its own voice from the speakers in this talk.
- What sounds like the reading itself is taken for KOLONİ's own voice from the speakers and left out. What may be
  either is not sent: it is put into the box, with a line that says so. Send it if you said it.
- A word said alone can be an order, and is not sent: "**Dur**", "**Stop**", "**Yeter**", "**Enough**", "**İptal**" or
  "**Cancel**" stops the reading and the answer, as **Stop** does, and what you said just before it does not go
  where it has not gone yet; "**Sus**", "**Bekle**" or "**Wait**" stops the reading alone; "**Sesi kapat**" or "**Stop listening**" ends the talk. In a sentence they are words as any other.
- While the Orchestrator's question waits, such a word is your answer to it ("Shall I go on?" - "Stop."): the
  Orchestrator reads it, and nothing is stopped behind your back. Press **Stop** to stop the work itself.
- A line over the message box says what it does now and what it heard last, with **Mute** and **End**. What you
  have written in the box stays there. Words that had not gone when the talk ends are put into the box.
- Opening another chat ends the talk. One page listens at a time: starting Talk or Dictate in another takes it over.

The Orchestrator is told that a message was spoken, so that it can ask you back when a name or a number may have
been misheard. A message that did not go (over the month's budget, say) is put into the box with the reason, and
the talk ends.

You can ask for a push aloud: a spoken message is your own word. The model that reads whether you asked for it is told
that it was said aloud, so that a misheard word, or somebody else's voice, can be weighed. What is heard while KOLONİ
reads aloud, in this tab or another of this browser, may hold its own voice from the speakers: a message, or an answer to a question, with any of it
counts as pasted, so it never [allows a push](permissions.md#two-keys-for-a-push). What you had said before the reading
began is sent as yours. KOLONİ does not know of a reading in another browser or on another device: its voice would count
as yours. Headphones keep the two apart best.

## Dictating

**Dictate** writes what you say into the message box where the cursor is, and nothing is sent. Press it again to
stop; typing stops it too, and so does opening another chat.

## Reading answers aloud

- **Read aloud**, under an answer, reads all of that answer; **Stop reading** stops. Code is not read out: it is
  said to be there.
- **Auto-read**, in the message box's row, reads each answer as it comes; it is lit while it is on.
- **What is read**, in Settings › **Voice**: a **Summary** (what the Orchestrator adds to be said: a
  sentence or two for a short answer, that much on each point for a long one. It is read when the work ends and shown under the answer;
  where it added none, the first two sentences are read) or the
  **Whole answer**, sentence by sentence as it is written.

Typing, sending a message and **Stop** end the reading.

## Settings

Settings › **Voice**: the models and what writes down, for every browser, and this browser's own choices, for every chat:

- **Written down by**: Automatic, the graphics card or the processor, for every browser
  ([On the graphics card](#on-the-graphics-card)).
- **What is read**, as above.
- **Microphone**, with **Try the microphone** under it: speak, and see a bar move with how loud it comes, and the words
  as they are written down. Press again to end it; 15 seconds without a word end it too. Nothing of it is sent to a chat
  or kept. It ends a talk that is on.
- **Voice** and its **Rate**: choose another and a sample is read in it at once. **Listen** reads it again. There are
  twenty-two: the model's own ten, and twelve that are each half and half of two of them, as their names say (**Voice 11 (1 and 2)**).
- **Let me interrupt while it reads**: on, any words of yours cut in. Off, only the words to stop do, and what else you
  say over the reading is not heard: for loud speakers whose sound the microphone hears.
- **How long it waits when you pause**, in a talk: **Short** (0.8 seconds), **Normal** (1.5) or **Long** (2.5). Then what
  you said is sent; in the middle of a sentence it waits for four seconds. A word to stop acts sooner, whichever you choose, and **Dictate** sends nothing, so it does not wait.
- **How the Orchestrator speaks**: up to 300 characters, sent with your message when a summary is to be read.

## On the graphics card

What you say can be written down by the graphics card in place of the processor. On ten recordings of one voice, an
NVIDIA RTX 5070 Ti took 0.1 seconds a sentence where the processor took 1.3, and got 9 % of the words wrong, not 15 %.
The words in the line come sooner, and a full processor does not slow them down.

It works on Windows (x64) and on Macs with Apple silicon and macOS 13.3 or newer. It was tried on Windows; the macOS part
is built and checked by GitHub, and not yet tried on a Mac. On Linux and on Intel Macs the processor writes, and so it does where KOLONİ's Python
was made for Intel (under Rosetta): Settings say so.

1. In Settings › **Voice**, press **Download** at **Writes down on the graphics card**: about 0.6 GB, Whisper from Hugging Face
   (`ggerganov/whisper.cpp`) and KOLONİ's own small library from its page on GitHub. It never downloads by itself. The part
   **Writes down what you say** is needed too: its detector finds where you speak, and it goes on where the card cannot.
2. **Written down by** says who does it, for every browser of this KOLONİ:
    - **Automatic**: the graphics card, once its part is here: an NVIDIA card on Windows, the Mac's own on Apple silicon.
      Else the processor.
    - **Graphics card**: any card the library can use, an AMD or Intel one too.
    - **Processor**: never the card.

The line under it names the card at work, or says why the processor writes. The card holds the model, some 850 MB of its
memory, from the start of a talk until five minutes after the last word heard or read.

Where the card fails at a sentence, the processor writes that same sentence down and goes on; the card is tried again after those five
minutes. Where the speech process ended while the card was at work, the processor writes until you press **Try the graphics
card again**, choose again, or restart KOLONİ. Reading aloud always runs on the processor.

## When something is wrong

- **"Nothing comes from this microphone"**: the chosen microphone has given plain silence since you started, often because the browser
  took another device than the one you speak into. Choose yours in the list beside the words. KOLONİ never changes
  it by itself.
- **The first words take long**: the models are opened when you start, and the listening one is large. You can
  talk already; it catches up.
- **"Stop" does nothing while it reads**: where the text being read holds the word "Stop" itself, a lone "Stop" may be
  taken for the reading's own voice. Say "Dur", or press **Stop**.
- **KOLONİ hears itself**: turn the speakers down, use headphones, or turn off **Let me interrupt while it reads**.
- **A word is written wrong**: names and short words are misheard most. Say it again in a sentence, or write it.
- **"The speech model does not answer"**: it took more than 30 seconds for one thing you said. The talk ends; press
  **Talk** again and the model is started afresh.
- **"What runs the voice models … is not installed"**: run KOLONİ's update, then open the page again.

## Privacy

KOLONİ keeps no sound, and writes no word you said into its log. Your spoken message is a message like any other:
it goes to the model provider you chose for the Orchestrator. Downloading the models is the only time Voice reaches
the internet ([Data and privacy](../security/privacy.md#what-leaves-your-machine)).
