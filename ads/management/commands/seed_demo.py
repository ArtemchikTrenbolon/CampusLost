from datetime import timedelta

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from ads.matching import _notify as notify_match
from ads.models import (Ad, AdPhoto, Building, Category, Location, Match, Message,
                        ModerationAction, Notification, ReturnRequest, Review)

DEMO_DOMAIN = '@example.com'
DEMO_PASSWORD = 'DemoPass123'
PHOTOS_DIR = settings.BASE_DIR / 'seed_photos'

MAIN = 'Главный корпус ИРИТ-РТФ'
T = 'Учебный корпус Т'

CATEGORIES = ['Документы', 'Ключи', 'Электроника', 'Одежда',
              'Сумки и рюкзаки', 'Карты и кошельки', 'Прочее']

BUILDINGS = {
    MAIN: ('ул. Мира, 32', ['Гардероб', 'Столовая', 'Аудитория Р-215', 'Аудитория Р-301', 'Холл 1 этажа']),
    T: ('ул. Тургенева, 4', ['Холл 1 этажа', 'Библиотека', 'Аудитория Т-101']),
}

USERS = [
    ('anna', 'Анна', 'Петрова', 'РИ-310001', 'anna.petrova', 'user'),
    ('ivan', 'Иван', 'Сидоров', 'РИ-310002', 'ivan.sidorov', 'user'),
    ('maria', 'Мария', 'Кузнецова', 'ФТ-320101', 'maria.kuznetsova', 'moderator'),
    ('dmitry', 'Дмитрий', 'Орлов', 'РИ-310001', 'dmitry.orlov', 'user'),
    ('ekaterina', 'Екатерина', 'Волкова', 'ИБ-330201', 'ekaterina.volkova', 'user'),
    ('sergey', 'Сергей', 'Морозов', 'ФТ-320105', 'sergey.morozov', 'user'),
    ('olga', 'Ольга', 'Новикова', 'ИБ-330203', 'olga.novikova', 'user'),
]

# (ключ, тип, название, описание, категория, корпус, место, автор, дней назад, фото, статус)
ADS = [
    ('student_lost', 'lost', 'Студенческий билет ИРИТ-РТФ',
     'Синяя обложка, внутри студенческий билет на имя Орлова Дмитрия. Потерял после пары, возможно, у гардероба.',
     'Документы', MAIN, 'Гардероб', 'dmitry', 2, None, 'active'),
    ('student_found', 'found', 'Найден студенческий билет',
     'Студенческий билет в синей обложке лежал на подоконнике у гардероба. Передам владельцу после проверки ФИО.',
     'Документы', MAIN, 'Гардероб', 'olga', 1, 'student_card.jpg', 'active'),

    ('keys_lost', 'lost', 'Ключи от ауд. Р-215 с брелком',
     'Связка из двух ключей с синим брелком. Скорее всего, обронил в коридоре у аудитории Р-215.',
     'Ключи', MAIN, 'Аудитория Р-215', 'ivan', 3, None, 'active'),
    ('keys_found', 'found', 'Ключи с синим брелком',
     'Нашла связку из двух ключей с синим брелком возле аудитории Р-215. Лежат на кафедре.',
     'Ключи', MAIN, 'Аудитория Р-215', 'ekaterina', 2, 'keys.jpg', 'active'),

    ('buds_lost', 'lost', 'Наушники AirPods в белом чехле',
     'Белый кейс с левым и правым наушником, на кейсе наклейка со звёздочкой. Забыл в столовой.',
     'Электроника', MAIN, 'Столовая', 'sergey', 3, None, 'active'),
    ('buds_found', 'found', 'Наушники AirPods',
     'Найден белый кейс с наушниками AirPods на столе в столовой. Находится у охраны на вахте.',
     'Электроника', MAIN, 'Столовая', 'anna', 2, 'earbuds.jpg', 'active'),

    ('bag_lost', 'lost', 'Чёрный рюкзак NewBalance',
     'Рюкзак чёрного цвета с серой молнией, внутри конспекты по дискретной математике и тетрадь.',
     'Сумки и рюкзаки', T, 'Аудитория Т-101', 'dmitry', 5, None, 'active'),
    ('bag_found', 'found', 'Рюкзак чёрный NewBalance',
     'Чёрный рюкзак NewBalance, внутри тетради по математике. Оставлен в аудитории Т-101.',
     'Сумки и рюкзаки', T, 'Аудитория Т-101', 'ivan', 4, 'backpack.jpg', 'active'),

    ('charger_lost', 'lost', 'Зарядное устройство Anker 65W',
     'Блок питания Anker 65W с кабелем USB-C в чёрной оплётке. Оставила в розетке на втором этаже.',
     'Электроника', MAIN, 'Аудитория Р-301', 'ekaterina', 6, 'charger.jpg', 'active'),
    ('umbrella_found', 'found', 'Зонт складной синий',
     'Складной зонт тёмно-синего цвета с деревянной ручкой. Забыт на скамейке в холле, лежит у вахты.',
     'Прочее', MAIN, 'Холл 1 этажа', 'anna', 1, 'umbrella.jpg', 'active'),
    ('flash_found', 'found', 'Серебристая флешка Kingston 64 ГБ',
     'Серебристая флешка Kingston на 64 ГБ, на колпачке царапины. Лежала на подоконнике в холле.',
     'Электроника', MAIN, 'Холл 1 этажа', 'olga', 1, None, 'active'),

    # Возврат в процессе: контакт установлен, идёт переписка
    ('jacket_lost', 'lost', 'Зелёная куртка Columbia',
     'Женская куртка зелёного цвета, размер M, в левом кармане перчатки. Оставила в гардеробе.',
     'Одежда', MAIN, 'Гардероб', 'olga', 4, None, 'active'),
    ('jacket_found', 'found', 'Куртка зелёного цвета',
     'Женская зелёная куртка, на бирке написано Columbia. Висела на спинке стула в читальном зале.',
     'Одежда', T, 'Библиотека', 'sergey', 3, 'jacket.jpg', 'active'),

    # Завершённые возвраты
    ('wallet_lost', 'lost', 'Кошелёк черный кожаный',
     'Черный кожаный кошелёк, внутри банковская карта и проездной. Обронила в столовой.',
     'Карты и кошельки', MAIN, 'Столовая', 'anna', 8, None, 'active'),
    ('wallet_found', 'found', 'Найден черный кошелёк',
     'Черный кожаный кошелёк с банковской картой лежал под столом в столовой. Готов передать владельцу.',
     'Карты и кошельки', MAIN, 'Столовая', 'dmitry', 7, 'wallet.jpg', 'active'),
    ('glasses_lost', 'lost', 'Очки в чёрной оправе',
     'Мужские очки для зрения в чёрной пластиковой оправе, в сером футляре. Забыл на подоконнике.',
     'Прочее', T, 'Библиотека', 'ivan', 9, None, 'active'),
    ('glasses_found', 'found', 'Найдены очки в чёрной оправе',
     'Очки в чёрной оправе и сером футляре лежали на подоконнике в библиотеке. Сдала на вахту.',
     'Прочее', T, 'Библиотека', 'olga', 8, 'glasses.jpg', 'active'),

    # На модерации
    ('scarf_pending', 'lost', 'Серый шарф с оленями',
     'Вязаный серый шарф с узором в виде оленей, шерсть. Потерян в коридоре второго этажа.',
     'Одежда', MAIN, 'Холл 1 этажа', 'ivan', 0, None, 'pending'),
    ('purse_pending', 'found', 'Белая сумка через плечо',
     'Небольшая белая сумка через плечо с серебристой цепочкой. Нашла в аудитории Т-101 после лекции.',
     'Сумки и рюкзаки', T, 'Аудитория Т-101', 'ekaterina', 0, None, 'pending'),

    # Снято модератором
    ('phone_removed', 'lost', 'Потерял телефон', 'помогите найти',
     'Электроника', MAIN, None, 'sergey', 2, None, 'removed'),
]


class Command(BaseCommand):
    help = 'Пересоздаёт демо-данные: пользователи, объявления, возвраты, отзывы'

    @transaction.atomic
    def handle(self, *args, **options):
        self.wipe()
        self.create_references()
        self.create_users()
        self.create_ads()
        self.create_returns()
        self.create_moderation_and_notifications()
        self.print_summary()

    def wipe(self):
        Notification.objects.all().delete()
        Ad.objects.all().delete()  # вместе с фото, совпадениями, возвратами, чатами, отзывами
        User.objects.filter(email__iendswith=DEMO_DOMAIN, is_superuser=False).delete()

    def create_references(self):
        self.categories = {name: Category.objects.get_or_create(name=name)[0] for name in CATEGORIES}
        self.buildings = {}
        self.locations = {}
        for name, (address, places) in BUILDINGS.items():
            building, _ = Building.objects.get_or_create(name=name, defaults={'address': address})
            self.buildings[name] = building
            for place in places:
                self.locations[(name, place)] = Location.objects.get_or_create(
                    building=building, name=place)[0]

    def create_users(self):
        self.users = {}
        for key, first, last, group, login, role in USERS:
            email = f'{login}{DEMO_DOMAIN}'
            self.users[key] = User.objects.create_user(
                username=email, email=email, password=DEMO_PASSWORD,
                first_name=first, last_name=last, group_name=group, role=role)

    def attach_photo(self, ad, filename):
        path = PHOTOS_DIR / filename
        if not path.exists():
            self.stdout.write(self.style.WARNING(f'Нет файла {filename}, объявление без фото'))
            return
        with open(path, 'rb') as file:
            photo = AdPhoto(ad=ad)
            photo.image.save(filename, File(file), save=True)

    def create_ads(self):
        self.ads = {}
        today = timezone.localdate()
        now = timezone.now()
        for index, row in enumerate(ADS):
            key, ad_type, title, description, category, building, place, author, days, photo, status = row
            ad = Ad.objects.create(
                type=ad_type, title=title, description=description,
                category=self.categories[category], building=self.buildings[building],
                location=self.locations.get((building, place)),
                event_date=today - timedelta(days=days), status=status,
                author=self.users[author])
            # разбрасываем время создания, чтобы лента и кабинет выглядели живыми
            created = now - timedelta(days=days, hours=(index * 5) % 12)
            Ad.objects.filter(pk=ad.pk).update(created_at=created)
            if photo:
                self.attach_photo(ad, photo)
            self.ads[key] = ad

    def make_return(self, lost, found, initiator, status, messages, completed_days_ago=None):
        completed = status == ReturnRequest.Status.COMPLETED
        ret = ReturnRequest.objects.create(
            lost_ad=self.ads[lost], found_ad=self.ads[found], initiator=self.users[initiator],
            status=status, finder_confirmed=completed, owner_confirmed=completed,
            completed_at=timezone.now() - timedelta(days=completed_days_ago) if completed else None)
        for sender, text in messages:
            Message.objects.create(return_request=ret, sender=self.users[sender], text=text)
        ad_status = Ad.Status.RETURNED if completed else Ad.Status.IN_RETURN
        Ad.objects.filter(pk__in=[self.ads[lost].pk, self.ads[found].pk]).update(status=ad_status)
        return ret

    def create_returns(self):
        self.make_return(
            'jacket_lost', 'jacket_found', 'olga', ReturnRequest.Status.CONTACT,
            [('sergey', 'Здравствуйте! Куртка у меня, лежит на вахте в корпусе Т.'),
             ('olga', 'Спасибо огромное! Могу забрать сегодня около 15:00, подойдёт?'),
             ('sergey', 'Да, подходите, скажите вахтёру, что за курткой Columbia.')])

        wallet = self.make_return(
            'wallet_lost', 'wallet_found', 'anna', ReturnRequest.Status.COMPLETED,
            [('dmitry', 'Добрый день! Нашёл ваш кошелёк в столовой, могу передать у главного входа.'),
             ('anna', 'Здравствуйте! Это мой кошелёк, спасибо! Завтра в 12:30 вам удобно?'),
             ('dmitry', 'Хорошо, договорились.')],
            completed_days_ago=6)
        Review.objects.create(return_request=wallet, author=self.users['anna'], target_user=self.users['dmitry'],
                              rating=5, comment='Быстро ответил, вернул всё в целости.')
        Review.objects.create(return_request=wallet, author=self.users['dmitry'], target_user=self.users['anna'],
                              rating=5, comment='Пришла вовремя, приятно иметь дело.')

        glasses = self.make_return(
            'glasses_lost', 'glasses_found', 'ivan', ReturnRequest.Status.COMPLETED,
            [('olga', 'Здравствуйте, очки у меня. Сдала их на вахту в библиотеке.'),
             ('ivan', 'Забрал, огромное спасибо!')],
            completed_days_ago=7)
        Review.objects.create(return_request=glasses, author=self.users['ivan'], target_user=self.users['olga'],
                              rating=5, comment='Сдала очки на вахту, всё на месте.')
        Review.objects.create(return_request=glasses, author=self.users['olga'], target_user=self.users['ivan'],
                              rating=4, comment='Забрал быстро, но на связь вышел не сразу.')

    def create_moderation_and_notifications(self):
        moderator = self.users['maria']

        # проверенные объявления обычных пользователей
        for ad in Ad.objects.exclude(status__in=[Ad.Status.PENDING, Ad.Status.REMOVED]):
            ModerationAction.objects.create(ad=ad, moderator=moderator,
                                            action=ModerationAction.Action.APPROVED)

        reason = 'Нет описания: укажите марку, цвет и приметы телефона.'
        removed = self.ads['phone_removed']
        ModerationAction.objects.create(ad=removed, moderator=moderator,
                                        action=ModerationAction.Action.REMOVED, reason=reason)

        # уведомления создаём заново и в нужном виде
        Notification.objects.all().delete()
        for match in Match.objects.filter(lost_ad__status=Ad.Status.ACTIVE,
                                          found_ad__status=Ad.Status.ACTIVE):
            notify_match(match)

        Notification.objects.create(
            user=self.users['sergey'],
            text=f'Ваше объявление «{removed.title}» снято модератором. Причина: {reason}')
        Notification.objects.create(
            user=self.users['olga'],
            text='Запрос по объявлению «Куртка зелёного цвета» принят. Контакт установлен, можно договариваться о встрече.')
        for user_key, title in (('anna', 'Кошелёк черный кожаный'), ('dmitry', 'Найден черный кошелёк'),
                                ('ivan', 'Очки в чёрной оправе'), ('olga', 'Найдены очки в чёрной оправе')):
            Notification.objects.create(
                user=self.users[user_key], is_read=True,
                text=f'Возврат по объявлению «{title}» завершён. Оставьте отзыв о второй стороне.')

    def print_summary(self):
        self.stdout.write(self.style.SUCCESS('Демо-данные созданы'))
        self.stdout.write(f'Объявлений: {Ad.objects.count()}, возвратов: {ReturnRequest.objects.count()}, '
                          f'совпадений: {Match.objects.count()}, отзывов: {Review.objects.count()}')
        self.stdout.write(f'Пароль всех демо-пользователей: {DEMO_PASSWORD}')
        for _, first, last, _, login, role in USERS:
            self.stdout.write(f'  {login}{DEMO_DOMAIN}  ({first} {last}, {role})')