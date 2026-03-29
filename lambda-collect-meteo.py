# Import des bibliothèques nécessaires
import json  # Pour manipuler les données JSON
import urllib.request  # Pour faire des requêtes HTTP (appel API)
import urllib.error  # Pour gérer les erreurs liées aux requêtes HTTP
import boto3  # SDK AWS pour interagir avec S3
import os  # Pour accéder aux variables d'environnement
from datetime import datetime  # Pour gérer les dates et heures


# Fonction principale exécutée par AWS Lambda
def lambda_handler(event, context):
    # ================================
    # 1. Récupération des paramètres
    # ================================

    # Clé API OpenWeather (stockée dans les variables d’environnement)
    api_key = os.environ['OPENWEATHER_API_KEY']

    # Nom du bucket S3 où les données seront stockées
    bucket_name = os.environ['S3_BUCKET_NAME']

    # Liste des villes (séparées par des virgules dans la variable d’environnement)
    villes = os.environ['VILLES'].split(',')

    # Création du client S3 pour interagir avec AWS S3
    s3 = boto3.client('s3')

    # Date et heure actuelle (UTC)
    now = datetime.utcnow()

    # Compteurs pour suivre les résultats
    succes = 0
    erreurs = 0

    # ================================
    # 2. Boucle sur chaque ville
    # ================================

    for ville in villes:
        try:
            # ================================
            # 3. Appel API OpenWeatherMap
            # ================================

            # Construction de l’URL avec :
            # - nom de la ville
            # - clé API
            # - unités en Celsius
            # - langue française
            url = f"https://api.openweathermap.org/data/2.5/weather?q={ville}&appid={api_key}&units=metric&lang=fr"

            # Envoi de la requête HTTP avec un timeout de 10 secondes
            with urllib.request.urlopen(url, timeout=10) as response:

                # Lecture et conversion de la réponse JSON en dictionnaire Python
                data = json.loads(response.read().decode('utf-8'))

            # ================================
            # 4. Construction du chemin S3
            # ================================

            # Organisation des fichiers dans S3 par date :
            # raw/YYYY/MM/DD/ville/fichier.json
            s3_key = (
                f"raw/{now.year:04d}/{now.month:02d}/{now.day:02d}"
                f"/{ville}/meteo_{now.hour:02d}h{now.minute:02d}.json"
            )

            # ================================
            # 5. Enrichissement des données
            # ================================

            # Ajout de la date de collecte dans les données
            data['collecte_timestamp'] = now.isoformat()

            # Ajout du nom de la ville demandée
            data['ville_requete'] = ville

            # ================================
            # 6. Sauvegarde dans S3
            # ================================

            s3.put_object(
                Bucket=bucket_name,  # Nom du bucket
                Key=s3_key,  # Chemin du fichier
                Body=json.dumps(data, ensure_ascii=False),  # Contenu JSON
                ContentType='application/json'  # Type du fichier
            )

            # Message de succès
            print(f"✅ {ville} → sauvegardé dans s3://{bucket_name}/{s3_key}")
            succes += 1

        # ================================
        # 7. Gestion des erreurs
        # ================================

        # Erreur HTTP (ex : 404, 401…)
        except urllib.error.HTTPError as e:
            print(f"❌ Erreur HTTP pour {ville} : {e.code} - {e.reason}")
            erreurs += 1

        # Erreur réseau (ex : pas de connexion)
        except urllib.error.URLError as e:
            print(f"❌ Erreur réseau pour {ville} : {e.reason}")
            erreurs += 1

        # Toute autre erreur inattendue
        except Exception as e:
            print(f"❌ Erreur inattendue pour {ville} : {str(e)}")
            erreurs += 1

    # ================================
    # 8. Résumé final
    # ================================

    print(f"\n📊 Résumé : {succes}/{len(villes)} villes collectées avec succès")

    # Retour de la fonction Lambda (réponse JSON)
    return {
        'statusCode': 200,
        'body': json.dumps({
            'succes': succes,
            'erreurs': erreurs,
            'total_villes': len(villes),
            'timestamp': now.isoformat()
        })
    }
