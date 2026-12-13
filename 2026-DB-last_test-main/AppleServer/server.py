from flask import Flask, request, jsonify
import mysql.connector

app = Flask(__name__)
GAME_ID = 1
DB_PASSWORD = None


def get_connection():
    return mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user="apple_user",
        password=DB_PASSWORD,
        database="gamedb",
        charset="utf8mb4",
    )


@app.errorhandler(mysql.connector.Error)
def handle_database_error(error):
    app.logger.error("%s", error)
    return jsonify({"error": "Database connection or query failed"}), 500


@app.route("/", methods=["GET"])
def home():
    return jsonify({"message": "Apple Game Server is running"})


@app.route("/health", methods=["GET"])
def health():
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            database = cursor.fetchone()[0]
    return jsonify({"status": "connected", "database": database})


@app.route("/score", methods=["POST"])
def save_score():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    player_name = data.get("player_name")
    score = data.get("score")
    play_time = data.get("play_time")

    if not isinstance(player_name, str):
        return jsonify({"error": "Invalid player_name"}), 400
    player_name = player_name.strip()
    if not 1 <= len(player_name) <= 20 or any(ord(c) < 32 for c in player_name):
        return jsonify({"error": "Invalid player_name"}), 400
    if type(score) is not int or not 0 <= score <= 170:
        return jsonify({"error": "Score must be between 0 and 170"}), 400
    if type(play_time) is not int or not 0 <= play_time <= 120:
        return jsonify({"error": "Play time must be between 0 and 120 seconds"}), 400

    with get_connection() as conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT player_id FROM player WHERE player_name = %s",
                    (player_name,),
                )
                player = cursor.fetchone()
                if player is None:
                    cursor.execute(
                        "INSERT INTO player (player_name, join_date) VALUES (%s, CURDATE())",
                        (player_name,),
                    )
                    player_id = cursor.lastrowid
                else:
                    player_id = player[0]

                # The MySQL AFTER INSERT trigger updates game_ranking.
                cursor.execute(
                    """INSERT INTO game_result
                       (player_id, game_id, game_score, play_time)
                       VALUES (%s, %s, %s, SEC_TO_TIME(%s))""",
                    (player_id, GAME_ID, score, play_time),
                )
                result_id = cursor.lastrowid
            conn.commit()
        except mysql.connector.Error:
            conn.rollback()
            raise

    return jsonify({"message": "Score saved", "player_id": player_id, "result_id": result_id})


@app.route("/ranking", methods=["GET"])
def ranking():
    game_id = request.args.get("game_id", GAME_ID, type=int)
    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cursor:
            cursor.execute(
                """SELECT gr.rank_position, p.player_name, g.game_name,
                          r.game_score, CAST(r.play_time AS CHAR) AS play_time
                   FROM game_ranking AS gr
                   INNER JOIN game_result AS r
                       ON gr.result_id = r.result_id AND gr.game_id = r.game_id
                   INNER JOIN player AS p ON r.player_id = p.player_id
                   INNER JOIN game AS g ON r.game_id = g.game_id
                   WHERE g.game_id = %s
                   ORDER BY gr.rank_position ASC
                   LIMIT 5""",
                (game_id,),
            )
            rankings = cursor.fetchall()
    return jsonify({"rankings": rankings})


@app.route("/results", methods=["GET"])
def results():
    game_id = request.args.get("game_id", GAME_ID, type=int)
    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cursor:
            cursor.execute(
                """SELECT r.result_id, p.player_name, g.game_name,
                          r.game_score, CAST(r.play_time AS CHAR) AS play_time
                   FROM game_result AS r
                   INNER JOIN player AS p ON r.player_id = p.player_id
                   INNER JOIN game AS g ON r.game_id = g.game_id
                   WHERE r.game_id = %s
                   ORDER BY r.game_score DESC, r.play_time ASC, r.result_id ASC""",
                (game_id,),
            )
            rows = cursor.fetchall()
    return jsonify({"results": rows})


if __name__ == "__main__":
    # Visible password input, as requested. Do not share screenshots with it.
    DB_PASSWORD = input("MySQL Password: ")
    try:
        with get_connection() as conn:
            print("\n[SUCCESS] MySQL connected!")
            print("[DATABASE] gamedb\n")
    except mysql.connector.Error as error:
        print("\n[ERROR] MySQL connection failed!")
        print(error)
        raise SystemExit(1)

    app.run(host="127.0.0.1", port=5000, debug=False, threaded=False)
