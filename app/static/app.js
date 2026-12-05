/* Выбор ударного слога: строим варианты прямо из введённого слова. */
(function () {
  "use strict";

  var form = document.querySelector("[data-analyze-form]");
  if (!form) return;

  var input = form.querySelector("[data-word-input]");
  var block = form.querySelector("[data-stress-block]");
  var options = form.querySelector("#stress-options");
  var hint = form.querySelector("#stress-hint");
  if (!input || !block || !options || !hint) return;

  var VOWELS = new Set(Array.from("аеёиоуыэюя"));
  var skipInitial = form.dataset.hasResult === "1";

  function splitIntoSyllables(word) {
    var letters = Array.from(word);
    var result = [];
    var buffer = "";

    letters.forEach(function (char, index) {
      if (VOWELS.has(char)) {
        result.push({ text: buffer + char, index: index });
        buffer = "";
      } else {
        buffer += char;
      }
    });

    if (buffer && result.length) {
      result[result.length - 1].text += buffer;
    }
    return result;
  }

  function makeOption(syllable, checked) {
    var label = document.createElement("label");
    label.className = "stress-option";

    var radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "stress";
    radio.value = String(syllable.index);
    radio.required = true;
    radio.checked = checked;

    var text = document.createElement("span");
    var letters = Array.from(syllable.text);
    var vowelPos = letters.findIndex(function (char) {
      return VOWELS.has(char);
    });

    letters.forEach(function (char, index) {
      if (index === vowelPos) {
        var strong = document.createElement("b");
        strong.textContent = char;
        text.appendChild(strong);
      } else {
        text.appendChild(document.createTextNode(char));
      }
    });

    label.appendChild(radio);
    label.appendChild(text);
    return label;
  }

  function render() {
    if (skipInitial) {
      skipInitial = false;
      block.hidden = true;
      return;
    }

    var word = input.value.trim().toLowerCase();
    var syllables = splitIntoSyllables(word);
    var previous = options.querySelector("input:checked");
    var previousValue = previous ? previous.value : null;

    options.replaceChildren();

    if (!word) {
      block.hidden = true;
      return;
    }

    block.hidden = false;

    if (syllables.length === 0) {
      hint.textContent = "В слове нет гласных — разбор невозможен.";
      return;
    }

    if (syllables.length === 1) {
      hint.textContent =
        "Ударение падает на единственную гласную: «" + syllables[0].text + "».";
      return;
    }

    hint.textContent = "В слове несколько гласных. Выберите ударный слог:";
    syllables.forEach(function (syllable) {
      options.appendChild(
        makeOption(syllable, String(syllable.index) === previousValue)
      );
    });
  }

  input.addEventListener("input", function () {
    skipInitial = false;
    render();
  });
  render();
})();
