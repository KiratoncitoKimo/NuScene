import os

def read_nuscene(filepath: str):
    return None

if __name__ == "__main__":
    for game_folder in [
        r"C:\Program Files (x86)\Steam\steamapps\common\Lego Indiana Jones 2\Extract",
        r"C:\Program Files (x86)\Steam\steamapps\common\LEGO Harry Potter\Extract",
        r"C:\Program Files (x86)\Steam\steamapps\common\LEGO Harry Potter\Extract Wii"
    ]:
        for root, _, files in os.walk(game_folder):
            for file in files:
                ext = os.path.splitext(file)[1].upper()

                if ext not in [".GSC", ".GHG"]:
                    continue

                filepath = os.path.join(root, file)
                nuscene = read_nuscene(filepath)
