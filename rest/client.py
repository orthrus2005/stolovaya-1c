"""Консольный клиент. Все HTTP-запросы собраны в функции menu."""
import json
from urllib.request import Request, ProxyHandler, build_opener
from urllib.error import HTTPError, URLError

def send(base, method, path, body=None):
    url = base + path
    print("\nКлиент  >", method, url)
    data = None
    if body is not None:
        text = json.dumps(body, ensure_ascii=False)
        print("          Content-Type: application/json")
        print("         ", text)
        data = text.encode("utf-8")
    request = Request(url, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        response = build_opener(ProxyHandler({})).open(request, timeout=20)
    except HTTPError as exc:
        response = exc
    with response:
        result = json.load(response)
        print("Сервер  < HTTP", response.status, response.reason)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result

def menu(port=8088):
    base = f"http://127.0.0.1:{port}/stolovaya/hs/api/v1"
    dishes = []
    section = ""
    while True:
        if not section:
            print("\nСТОЛОВАЯ   /   REST-клиент")
            print("  1    GET     Получить данные")
            print("  2    POST    Отправить данные")
            print("  0    Выход")
        elif section == "1":
            print("\nGET   /   Получить данные")
            print("  1.1   Блюда и цены        /dishes")
            print("  1.2   Роли                /roles")
            print("  1.3   Остатки на складах  /stock")
            print("  0     Назад")
        else:
            print("\nPOST   /   Отправить данные")
            print("  2.1   Расчёт стоимости    /total")
            print("  0     Назад")
        choice = input("Ваш выбор > ").strip().replace(",", ".")
        if choice == "0":
            if not section:
                return
            section = ""
            continue
        if not section and choice in ("1", "2"):
            section = choice
            continue
        if section and choice in ("1", "2", "3"):
            choice = section + "." + choice
        try:
            if choice == "1.1":
                dishes = send(base, "GET", "/dishes").get("items", [])
            elif choice == "1.2":
                send(base, "GET", "/roles")
                print("active = true у ролей текущего сеанса 1С.")
            elif choice == "1.3":
                send(base, "GET", "/stock")
            elif choice == "2.1":
                if not dishes:
                    dishes = send(base, "GET", "/dishes").get("items", [])
                if not dishes:
                    print("Нет доступных блюд.")
                    continue
                for n, dish in enumerate(dishes, 1):
                    print(f"  {n}   {dish['name']}   {dish['price']} руб.")
                n = int(input("Номер блюда > "))
                if not 1 <= n <= len(dishes):
                    print("Такого номера нет.")
                    continue
                quantity = int(input("Сколько порций > "))
                order = {"code": dishes[n-1]["code"], "quantity": quantity}
                result = send(base, "POST", "/total", order)
                if "total" in result:
                    print(f"Итого: {result['quantity']} × {result['price']} = {result['total']} руб.")
                elif result.get("error") == "invalid_order":
                    print("Укажите положительное целое количество порций.")
            else:
                print("Выберите номер из меню.")
        except (URLError, OSError):
            print("Сервер недоступен. Проверьте запуск 1С.")
        except ValueError:
            print("Введите целое число.")

if __name__ == "__main__":
    menu()
