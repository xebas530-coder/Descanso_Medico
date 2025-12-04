from werkzeug.security import generate_password_hash

def generar_contraseña():
    # Pedir la contraseña al usuario
    contraseña = input("Ingresa la contraseña a encriptar: ")

    # Generar el hash de la contraseña
    contraseña_hash = generate_password_hash(contraseña)
    
    # Mostrar el hash generado
    print("Contraseña encriptada: ", contraseña_hash)

if __name__ == "__main__":
    generar_contraseña()
