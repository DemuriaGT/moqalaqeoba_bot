import json
import random
import asyncio
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import ReplyKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

# --- НАСТРОЙКИ ---
TOKEN = "8269266664:AAGEt3cEHfQxRrgQthPAp_PVUmGr_rCrt6w"

# Состояния для отслеживания процесса теста
class QuizState(StatesGroup):
    working = State()

bot = Bot(token=TOKEN)
dp = Dispatcher()

# Загрузка данных из трех файлов
def load_data(filename):
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Ошибка: Файл {filename} не найден!")
        return []

data_geo = load_data('questions_language.json')
data_hist = load_data('questions_history.json')
data_law = load_data('questions_law.json')

letter_to_index = {"A": 0, "B": 1, "C": 2, "D": 3}

# Главное меню
def main_menu_kb():
    builder = ReplyKeyboardBuilder()
    builder.button(text="🇬🇪 Грузинский язык (10 вопросов)")
    builder.button(text="📜 История (10 вопросов)")
    builder.button(text="⚖️ Право (10 вопросов)")
    builder.button(text="🔥 Все темы сразу (30 вопросов)")
    builder.adjust(1) # Кнопки в столбик
    return builder.as_markup(resize_keyboard=True)

def cancel_kb():
    builder = ReplyKeyboardBuilder()
    builder.button(text="🔙 Прервать тест и выйти в меню")
    return builder.as_markup(resize_keyboard=True)

@dp.message(Command("start"))
@dp.message(F.text == "🔙 В меню")
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Выберите тему экзамена для тренировки:",
        reply_markup=main_menu_kb()
    )
@dp.message(F.text == "🔙 Прервать тест и выйти в меню")
async def process_cancel(message: types.Message, state: FSMContext):
    await state.clear() # Бот "забывает" про текущий тест
    await message.answer(
        "Тест прерван. Вы вернулись в главное меню.",
        reply_markup=main_menu_kb() # Показываем кнопки выбора тем
    )

@dp.message(F.text.in_({"🇬🇪 Грузинский язык (10 вопросов)", "📜 История (10 вопросов)", "⚖️ Право (10 вопросов)", "🔥 Все темы сразу (30 вопросов)"}))
async def start_quiz(message: types.Message, state: FSMContext):
    # Формируем пул вопросов в зависимости от выбора
    if "Грузинский" in message.text:
        questions_pool = random.sample(data_geo, min(len(data_geo), 10))
    elif "История" in message.text:
        questions_pool = random.sample(data_hist, min(len(data_hist), 10))
    elif "Право" in message.text:
        questions_pool = random.sample(data_law, min(len(data_law), 10))
    else: # Все темы
        q1 = random.sample(data_geo, min(len(data_geo), 10))
        q2 = random.sample(data_hist, min(len(data_hist), 10))
        q3 = random.sample(data_law, min(len(data_law), 10))
        questions_pool = q1 + q2 + q3
        random.shuffle(questions_pool)

    # Сохраняем вопросы в "память" бота для этого юзера
    await state.update_data(questions=questions_pool, current_idx=0, score=0)
    await state.set_state(QuizState.working)
    
    await message.answer(f"Начинаем тест! Всего вопросов: {len(questions_pool)}", 
                         reply_markup=types.ReplyKeyboardRemove())
    await send_next_question(message.from_user.id, state)

# 1. Изменяем функцию отправки — теперь ей нужен только user_id
async def send_next_question(user_id: int, state: FSMContext):
    data = await state.get_data()
    questions = data.get('questions', [])
    idx = data.get('current_idx', 0)

    if idx < len(questions):
        q = questions[idx]
        raw_options = q["options"] # Это словарь {"A": "текст...", "B": "..."}
        options_list = list(raw_options.values())
        correct_id = letter_to_index[q["correct"]]
        
        # Проверяем длину самого длинного варианта ответа
        max_option_len = max(len(opt) for opt in options_list)
        
        # Лимит Телеграма — 100 символов на вариант ответа
        if max_option_len > 100:
            # Если текст слишком длинный, формируем красивое текстовое сообщение
            full_text = f"<b>Вопрос {idx+1}/{len(questions)}:</b>\n{q['question']}\n\n"
            for letter, text in raw_options.items():
                full_text += f"<b>{letter}:</b> {text}\n"
            
            # Отправляем текст (parse_mode='HTML' позволит использовать жирный шрифт)
            await bot.send_message(user_id, full_text, parse_mode='HTML', reply_markup=cancel_kb())
            
            # В опросе оставляем только буквы
            poll_options = [f"Вариант {letter}" for letter in raw_options.keys()]
        else:
            # Если всё короткое, используем обычный режим (текст внутри опроса)
            poll_options = options_list

        # Отправляем сам опрос
        await bot.send_poll(
            chat_id=user_id,
            question=f"Выберите правильный ответ (Вопрос {idx+1}):" if max_option_len > 100 else f"[{idx+1}/{len(questions)}] {q['question']}"[:300],
            options=poll_options,
            type='quiz',
            correct_option_id=correct_id,
            is_anonymous=False,
            explanation="Правильный ответ отмечен в тексте выше." if max_option_len > 100 else None,
            reply_markup=cancel_kb()
        )
    else:
        # Тест закончен
        score = data.get('score', 0)
        await bot.send_message(
            user_id, 
            f"✅ Тест завершен!\nВаш результат: {score} из {len(questions)}", 
            reply_markup=main_menu_kb()
        )
        await state.clear()

# Обработка ответа на опрос
@dp.poll_answer()
async def handle_poll_answer(poll_answer: types.PollAnswer, state: FSMContext):
    data = await state.get_data()
    if not data: 
        return

    questions = data['questions']
    idx = data['current_idx']
    current_score = data['score']

    # Проверяем ответ
    correct_id = letter_to_index[questions[idx]["correct"]]
    if poll_answer.option_ids[0] == correct_id:
        current_score += 1

    # Обновляем прогресс
    await state.update_data(current_idx=idx + 1, score=current_score)
    
    # Запускаем следующий вопрос, передавая ID пользователя напрямую
    await send_next_question(poll_answer.user.id, state)

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())