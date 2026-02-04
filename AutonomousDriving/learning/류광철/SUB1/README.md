# 라즈베리파이5를 통한 AIoT 시스템 구축

## 1. Flask를 이용한 웹 서버 구축

(1) Flask 서버

Flask는 파이썬으로 작성된 마이크로 웹 프레임워크, 웹 애플리케이션을 쉽게 개발 가능

서버 구조

![image](/img/1.png)

가상환경 파서 → pip install flask

![image](/img/2.png)

```python
from flask import Flask, render_template, request

app = Flask(__name__)
@app.route('/', methods=["GET"])

def index():
    return render_template("index.html")
@app.route('/button', methods=['POST'])

def button():
    user_input = request.form['inputText']
    print("입력 값", user_input)
    numt_list = []
    for i in range(1, int(user_input)+1):
        if int(user_input)%i == 0:
            numt_list.append(i)
    print("출력 값", numt_list)
    return render_template("index.html", user_input=numt_list)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=1234)
```

---

## 2. 웹을 통한 공공데이터 수집 및 출력 (실시간 환율 데이터 표시기)

![image](/img/3.png)
![image](/img/4.jpg)
![image](/img/5.png)

```python
export EXIM_AUTHKEY="RID6dwwEnCPUkYI0XoYFXxf0CEqJd9Do"
python app.py
```

## 3. 웹을 통한 공공데이터 수집 및 출력 (지역별 날씨 예보)

![image](/img/6.png)
![image](/img/7.jpg)