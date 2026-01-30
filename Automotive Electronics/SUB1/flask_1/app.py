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