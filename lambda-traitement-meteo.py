# ================================
# 1. Import des bibliothèques
# ================================

import json  # Manipulation JSON
import boto3  # SDK AWS
import os  # Variables d’environnement
from datetime import datetime  # Gestion des dates
from decimal import Decimal  # Type compatible avec DynamoDB (pas de float)


# ================================
# 2. Fonction principale Lambda
# ================================

def lambda_handler(event, context):
    # Connexion aux services AWS
    s3 = boto3.client('s3')  # Client S3
    dynamodb = boto3.resource('dynamodb')  # Ressource DynamoDB

    # Récupération des variables d’environnement
    bucket_name = os.environ['S3_BUCKET_NAME']
    table_name = os.environ['DYNAMODB_TABLE']

    # Accès à la table DynamoDB
    table = dynamodb.Table(table_name)

    # Compteurs
    succes = 0
    erreurs = 0

    # ================================
    # 3. Détection des fichiers à traiter
    # ================================

    # Cas 1 : déclenché automatiquement par S3 (event)
    if 'Records' in event:
        fichiers = [
            {
                'bucket': r['s3']['bucket']['name'],
                'key': r['s3']['object']['key']
            }
            for r in event['Records']
        ]

    # Cas 2 : exécution manuelle → on lit les fichiers du jour
    else:
        now = datetime.utcnow()

        # Chemin des fichiers "raw" du jour
        prefix = f"raw/{now.year:04d}/{now.month:02d}/{now.day:02d}/"

        # Liste des objets S3 dans ce dossier
        response = s3.list_objects_v2(Bucket=bucket_name, Prefix=prefix)

        fichiers = [
            {'bucket': bucket_name, 'key': obj['Key']}
            for obj in response.get('Contents', [])
        ]

    # ================================
    # 4. Traitement de chaque fichier
    # ================================

    for fichier in fichiers:
        try:
            # Lecture du fichier depuis S3
            response = s3.get_object(
                Bucket=fichier['bucket'],
                Key=fichier['key']
            )

            # Conversion JSON → dictionnaire Python
            data = json.loads(response['Body'].read().decode('utf-8'))

            # ================================
            # 5. Extraction des données utiles
            # ================================

            # Nom de la ville
            ville = data.get('name', data.get('ville_requete', 'inconnu'))

            # Timestamp de collecte
            timestamp = data.get('collecte_timestamp', datetime.utcnow().isoformat())
            dt = datetime.fromisoformat(timestamp)

            # Données météo principales
            temp = data['main']['temp']
            temp_min = data['main']['temp_min']
            temp_max = data['main']['temp_max']
            humidite = data['main']['humidity']
            pression = data['main']['pressure']
            vent_vitesse = data['wind']['speed']

            # Précipitations (optionnel)
            precipitation = 0
            if 'rain' in data:
                precipitation = data['rain'].get('1h', data['rain'].get('3h', 0))

            # Condition météo
            condition = data['weather'][0]['description'] if data.get('weather') else 'inconnue'

            # ================================
            # 6. Construction des clés
            # ================================

            # Clé partition DynamoDB (ville + date)
            ville_date = f"{ville}#{dt.strftime('%Y-%m-%d')}"

            # Heure de la mesure
            heure = dt.strftime('%H:%M')

            # ================================
            # 7. Transformation des données
            # ================================

            # IMPORTANT : DynamoDB n’accepte pas float → on utilise Decimal
            item = {
                'ville_date': ville_date,
                'heure': heure,
                'ville': ville,
                'date': dt.strftime('%Y-%m-%d'),

                'temperature': Decimal(str(round(temp, 2))),
                'temp_min': Decimal(str(round(temp_min, 2))),
                'temp_max': Decimal(str(round(temp_max, 2))),
                'humidite': Decimal(str(humidite)),
                'pression': Decimal(str(pression)),

                # Conversion m/s → km/h
                'vent_kmh': Decimal(str(round(vent_vitesse * 3.6, 2))),

                'precipitation_mm': Decimal(str(precipitation)),
                'condition': condition,

                # Métadonnées
                's3_source': fichier['key'],
                'traite_le': datetime.utcnow().isoformat()
            }

            # ================================
            # 8. Sauvegarde DynamoDB
            # ================================

            table.put_item(Item=item)
            print(f"✅ {ville} {dt.strftime('%Y-%m-%d %H:%M')} → DynamoDB OK")

            # ================================
            # 9. Sauvegarde dans processed/
            # ================================

            # Chemin S3 des données transformées
            processed_key = (
                f"processed/{dt.year:04d}/{dt.month:02d}/{dt.day:02d}"
                f"/{ville}/meteo_{dt.hour:02d}h{dt.minute:02d}.json"
            )

            # Conversion Decimal → float (JSON ne supporte pas Decimal)
            item_json = {
                k: float(v) if isinstance(v, Decimal) else v
                for k, v in item.items()
            }

            # Sauvegarde dans S3
            s3.put_object(
                Bucket=bucket_name,
                Key=processed_key,
                Body=json.dumps(item_json, ensure_ascii=False),
                ContentType='application/json'
            )

            print(f"✅ {ville} → processed/ OK : {processed_key}")
            succes += 1

        # ================================
        # 10. Gestion des erreurs
        # ================================

        except KeyError as e:
            print(f"❌ Champ manquant dans {fichier['key']} : {str(e)}")
            erreurs += 1

        except Exception as e:
            print(f"❌ Erreur pour {fichier['key']} : {str(e)}")
            erreurs += 1

    # ================================
    # 11. Résumé final
    # ================================

    print(f"\n📊 Résumé : {succes} fichiers traités, {erreurs} erreurs")

    return {
        'statusCode': 200,
        'body': json.dumps({
            'succes': succes,
            'erreurs': erreurs,
            'total': succes + erreurs
        })
    }
