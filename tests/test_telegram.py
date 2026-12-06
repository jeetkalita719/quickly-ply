"""Ticket 04: the real Telegram transport, driven against a local fake of the Bot API."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from quickly_ply.adapters.telegram import TelegramChat
from quickly_ply.ports import Button, ButtonTapped, Document, FileReceived, Outgoing, TextReceived
from tests.conftest import ME, STRANGER
from tests.fake_bot_api import TOKEN, FakeBotApi


@pytest.fixture
def api() -> Iterator[FakeBotApi]:
    fake = FakeBotApi()
    yield fake
    fake.close()


@pytest.fixture
def chat(api: FakeBotApi) -> TelegramChat:
    return TelegramChat(TOKEN, allowed_user_id=ME, api_base=api.base_url, poll_seconds=0)


def test_only_the_allowed_users_messages_come_through(api: FakeBotApi, chat: TelegramChat) -> None:
    api.user_sends(STRANGER, "https://forms.gle/stranger")
    api.user_sends(ME, "https://forms.gle/mine")

    assert chat.receive() == [TextReceived(ME, "https://forms.gle/mine")]


def test_a_message_from_no_user_at_all_is_ignored(api: FakeBotApi, chat: TelegramChat) -> None:
    api.channel_posts("https://forms.gle/anonymous")
    api.user_sends(ME, "https://forms.gle/mine")

    assert chat.receive() == [TextReceived(ME, "https://forms.gle/mine")]


def test_the_allowed_users_button_taps_come_through_and_are_answered(api: FakeBotApi, chat: TelegramChat) -> None:
    api.user_taps(STRANGER, "submit:1")
    api.user_taps(ME, "submit:1")

    assert chat.receive() == [ButtonTapped(ME, "submit:1")]
    # Answering stops the spinner on the user's button; the stranger's tap gets no answer at all.
    assert len(api.calls_to("answerCallbackQuery")) == 1


def test_a_tap_too_old_for_telegram_to_answer_still_comes_through(api: FakeBotApi, chat: TelegramChat) -> None:
    api.reject_answers = True  # As Telegram does for a tap made while the bot was down.
    api.user_taps(ME, "submit:1")

    assert chat.receive() == [ButtonTapped(ME, "submit:1")]


def test_a_file_the_allowed_user_sends_comes_through_with_its_content(api: FakeBotApi, chat: TelegramChat) -> None:
    api.user_sends_file(STRANGER, "profile.json", b'{"theirs": true}')
    api.user_sends_file(ME, "profile.json", b'{"mine": true}')

    assert chat.receive() == [FileReceived(ME, "profile.json", b'{"mine": true}')]
    # Only the allowed user's file is downloaded.
    assert len(api.calls_to("getFile")) == 1


def test_a_file_telegram_will_not_hand_over_is_dropped_and_the_rest_come_through(
    api: FakeBotApi, chat: TelegramChat
) -> None:
    api.user_sends_file(ME, "huge.json", b"{}", too_big=True)
    api.user_sends(ME, "/status")

    assert chat.receive() == [TextReceived(ME, "/status")]
    assert chat.receive() == []


def test_each_update_is_received_once(api: FakeBotApi, chat: TelegramChat) -> None:
    api.user_sends(ME, "first")
    assert chat.receive() == [TextReceived(ME, "first")]

    api.user_sends(ME, "second")
    assert chat.receive() == [TextReceived(ME, "second")]
    assert chat.receive() == []


def test_a_message_with_buttons_goes_to_the_allowed_user(api: FakeBotApi, chat: TelegramChat) -> None:
    chat.send(Outgoing("Acme Robotics: ML Engineer", buttons=(Button("Submit", "submit:1"), Button("Skip", "skip:1"))))

    [call] = api.calls
    assert call.method == "sendMessage"
    assert call.params["chat_id"] == ME
    assert call.params["text"] == "Acme Robotics: ML Engineer"
    assert call.params["reply_markup"] == {"inline_keyboard": [[
        {"text": "Submit", "callback_data": "submit:1"}, {"text": "Skip", "callback_data": "skip:1"}]]}


def test_long_button_labels_get_a_row_each_so_a_phone_shows_them_whole(api: FakeBotApi, chat: TelegramChat) -> None:
    chat.send(Outgoing("Found 2 Leads: 0 new.", buttons=(
        Button("Reopen Acme Robotics: ML Engineer", "reopen:1"),
        Button("Reopen Globex: Data Analyst", "reopen:2"),
    )))

    [call] = api.calls
    assert call.params["reply_markup"] == {"inline_keyboard": [
        [{"text": "Reopen Acme Robotics: ML Engineer", "callback_data": "reopen:1"}],
        [{"text": "Reopen Globex: Data Analyst", "callback_data": "reopen:2"}],
    ]}


def test_copyable_values_go_as_code_that_copies_with_a_tap(api: FakeBotApi, chat: TelegramChat) -> None:
    # Telegram counts offsets in UTF-16 code units, in which the rocket is two long.
    text = "🚀 Globex: handed over\n• Name: Asha\n• Also: Asha Verma\n• Notice: 30 days"

    chat.send(Outgoing(text, copyable=("Asha", "Asha Verma", "30 days")))

    [call] = api.calls
    assert call.params["text"] == text
    assert call.params["entities"] == [
        {"type": "code", "offset": 31, "length": 4},
        {"type": "code", "offset": 44, "length": 10},
        {"type": "code", "offset": 65, "length": 7},
    ]


def test_text_too_long_for_one_message_is_split_at_lines_with_the_buttons_last(
    api: FakeBotApi, chat: TelegramChat
) -> None:
    # Telegram refuses a message over 4096 characters, which a long /profile or /status can be.
    lines = [f"• Saved answer {n}: {'a long answer ' * 4}" for n in range(150)]
    text = "Your Profile\n" + "\n".join(lines)

    chat.send(Outgoing(text, buttons=(Button("Skip", "skip:1"),), copyable=("Saved answer 149",)))

    calls = api.calls_to("sendMessage")
    assert len(calls) == 3
    assert all(len(c.params["text"]) <= 4096 for c in calls)
    assert "\n".join(c.params["text"] for c in calls) == text
    assert [("reply_markup" in c.params) for c in calls] == [False, False, True]
    assert "entities" in calls[-1].params and "entities" not in calls[0].params


SCREENSHOT = b"\x89PNG fake screenshot bytes"


def test_a_screenshot_goes_as_a_photo_captioned_with_the_text(api: FakeBotApi, chat: TelegramChat) -> None:
    chat.send(Outgoing("Submitted ✓ Acme Robotics", photos=(SCREENSHOT,)))

    [call] = api.calls
    assert call.method == "sendPhoto"
    assert call.params["caption"] == "Submitted ✓ Acme Robotics"
    assert call.files["photo"] == SCREENSHOT


def test_copyable_values_in_a_caption_copy_with_a_tap_too(api: FakeBotApi, chat: TelegramChat) -> None:
    chat.send(Outgoing("Notice period: 30 days", photos=(SCREENSHOT,), copyable=("30 days",)))

    [call] = api.calls
    assert call.method == "sendPhoto"
    assert call.params["caption_entities"] == [{"type": "code", "offset": 15, "length": 7}]


def test_text_too_long_for_a_caption_follows_the_photo_with_the_buttons(api: FakeBotApi, chat: TelegramChat) -> None:
    review = "Acme Robotics: ML Engineer\n" + "\n".join(f"• Field {n}: a value from the Profile" for n in range(60))

    chat.send(Outgoing(review, photos=(SCREENSHOT,), buttons=(Button("Submit", "submit:1"),)))

    photo, text = api.calls
    assert photo.method == "sendPhoto" and photo.files["photo"] == SCREENSHOT
    assert "caption" not in photo.params and "reply_markup" not in photo.params
    assert text.method == "sendMessage" and text.params["text"] == review
    assert text.params["reply_markup"] == {"inline_keyboard": [[{"text": "Submit", "callback_data": "submit:1"}]]}


def test_a_screenshot_telegram_refuses_as_a_photo_goes_as_a_document(api: FakeBotApi, chat: TelegramChat) -> None:
    api.reject_photos = True  # As Telegram does for a full-page screenshot taller than 20 times its width.

    chat.send(Outgoing("Submitted ✓ Acme Robotics", photos=(SCREENSHOT,)))

    refused, sent = api.calls
    assert refused.method == "sendPhoto"
    assert sent.method == "sendDocument"
    assert sent.params["caption"] == "Submitted ✓ Acme Robotics"
    assert sent.files["document"] == SCREENSHOT


PAGES = (b"\x89PNG page one", b"\x89PNG page two", b"\x89PNG page three")


def test_several_screenshots_go_as_one_album_followed_by_the_text_and_buttons(
    api: FakeBotApi, chat: TelegramChat
) -> None:
    chat.send(Outgoing("Globex: Data Scientist", photos=PAGES, buttons=(Button("Submit", "submit:1"),)))

    album, text = api.calls
    assert album.method == "sendMediaGroup"
    assert [m["type"] for m in album.params["media"]] == ["photo", "photo", "photo"]
    assert [album.files[m["media"].removeprefix("attach://")] for m in album.params["media"]] == list(PAGES)
    # Telegram can't put buttons on an album, so the text carries them.
    assert text.method == "sendMessage" and text.params["text"] == "Globex: Data Scientist"
    assert text.params["reply_markup"] == {"inline_keyboard": [[{"text": "Submit", "callback_data": "submit:1"}]]}


def test_an_album_of_more_than_ten_screenshots_goes_in_albums_of_ten(api: FakeBotApi, chat: TelegramChat) -> None:
    pages = tuple(f"\x89PNG page {n}".encode() for n in range(12))

    chat.send(Outgoing("Globex: Data Scientist", photos=pages))

    first, second, text = api.calls
    assert (first.method, len(first.params["media"])) == ("sendMediaGroup", 10)
    assert (second.method, len(second.params["media"])) == ("sendMediaGroup", 2)
    assert text.method == "sendMessage"


def test_an_album_telegram_refuses_as_photos_goes_as_documents(api: FakeBotApi, chat: TelegramChat) -> None:
    api.reject_photos = True

    chat.send(Outgoing("Globex: Data Scientist", photos=PAGES))

    refused, sent, _ = api.calls
    assert refused.method == "sendMediaGroup" and refused.params["media"][0]["type"] == "photo"
    assert sent.method == "sendMediaGroup"
    assert [m["type"] for m in sent.params["media"]] == ["document", "document", "document"]
    assert [sent.files[m["media"].removeprefix("attach://")] for m in sent.params["media"]] == list(PAGES)


RESUME = Document("Asha_Verma_Resume.pdf", b"%PDF-1.7 fake resume bytes")


def test_an_attached_document_goes_first_under_its_name_and_the_review_follows(
    api: FakeBotApi, chat: TelegramChat
) -> None:
    chat.send(Outgoing("Acme Robotics: ML Engineer", photos=(SCREENSHOT,), document=RESUME,
                       buttons=(Button("Submit", "submit:1"),)))

    document, photo = api.calls
    assert document.method == "sendDocument"
    assert document.params["chat_id"] == str(ME)
    assert document.files["document"] == RESUME.content
    assert document.filenames["document"] == "Asha_Verma_Resume.pdf"
    assert "caption" not in document.params and "reply_markup" not in document.params
    assert photo.method == "sendPhoto" and photo.params["caption"] == "Acme Robotics: ML Engineer"
    assert photo.params["reply_markup"] == {"inline_keyboard": [[{"text": "Submit", "callback_data": "submit:1"}]]}


def test_a_document_without_a_screenshot_is_followed_by_the_text(api: FakeBotApi, chat: TelegramChat) -> None:
    chat.send(Outgoing("Globex: handed over", document=RESUME))

    document, text = api.calls
    assert document.method == "sendDocument" and document.filenames["document"] == "Asha_Verma_Resume.pdf"
    assert text.method == "sendMessage" and text.params["text"] == "Globex: handed over"
