import os
import time
import random
import struct
BREEDS = [
    "Labrador Retriever", "German Shepherd", "Golden Retriever", "French Bulldog", "Bulldog",
    "Poodle", "Beagle", "Rottweiler", "German Shorthaired Pointer", "Dachshund",
    "Siberian Husky", "Great Dane", "Doberman Pinscher", "Australian Shepherd", "Cavalier King Charles Spaniel",
    "Shih Tzu", "Boston Terrier", "Havanese", "Shetland Sheepdog", "Brittany",
    "Pembroke Welsh Corgi", "Boxer", "Miniature Schnauzer", "Cocker Spaniel", "Bichon Frise",
    "English Springer Spaniel", "Chihuahua", "Maltese", "Pomeranian", "Border Collie",
    "Bernese Mountain Dog", "Weimaraner", "Vizsla", "Irish Setter", "Rhodesian Ridgeback",
    "Akita", "Samoyed", "Alaskan Malamute", "English Mastiff", "Newfoundland"
]

NAMES = [
    "Bella", "Max", "Charlie", "Cooper", "Daisy", "Lucy", "Milo", "Buddy", "Bailey", "Bear",
    "Luna", "Sadie", "Molly", "Maggie", "Sophie", "Chloe", "Zoe", "Lola", "Ruby", "Roxy",
    "Gracie", "Ellie", "Duke", "Rocky", "Tucker", "Jack", "Zeke", "Leo", "Jax", "Finn",
    "Oscar", "Gus", "Winston", "Archie", "Harley", "Toby", "Sam", "Bentley", "Oliver", "Rex",
    "Shadow", "Diesel", "Thor", "Ace", "Hunter", "Rusty", "Scout", "Bandit", "Riley", "Buster",
    "Mochi", "Koda", "Nala", "Ziggy", "Piper", "Milo", "Jasper", "Atlas", "Finnegan", "Winnie"
]

def generate_data(csv_path="data.csv", target_gb=1.1):
    start_time = time.time()
    target_bytes = int(target_gb * 1024**3)
    bin_path = os.path.splitext(csv_path)[0] + ".bin"
    
    # ПРЕДВАРИТЕЛЬНАЯ ГЕНЕРАЦИЯ СТРОК (Кэш)
    breed_bytes = [b.encode('utf-8') for b in BREEDS]
    name_bytes = [n.encode('utf-8') for n in NAMES]
    age_bytes = [str(i).encode('utf-8') for i in range(20)]
    # Кэшируем веса с одной запятой: 10.5 -> b"10.5"
    weight_bytes = [f"{round(random.uniform(2.5, 95.0), 1):.1f}".encode('utf-8') for _ in range(1000)]

    BLOCK_SIZE = 100_000 
    
    with open(csv_path, 'wb', buffering=10*1024*1024) as f_csv, \
         open(bin_path, 'wb', buffering=10*1024*1024) as f_bin:

        while os.path.getsize(csv_path) < target_bytes:
            csv_buffer = bytearray()
            bin_buffer = bytearray()
            
            # Используем random.choices для массовой выборки (быстрее цикла)
            b_choices = random.choices(breed_bytes, k=BLOCK_SIZE)
            n_choices = random.choices(name_bytes, k=BLOCK_SIZE)
            a_choices = random.choices(age_bytes, k=BLOCK_SIZE)
            w_choices = random.choices(weight_bytes, k=BLOCK_SIZE)
            
            for i in range(BLOCK_SIZE):
                b = b_choices[i]
                n = n_choices[i]
                a = a_choices[i]
                w = w_choices[i]
                
                # CSV
                csv_buffer.extend(b + b',' + n + b',' + a + b',' + w + b'\n')
                
                # BIN (структура должна быть фиксированной для C++)
                f_bin.write(struct.pack('B', len(b)) + b + struct.pack('B', len(n)) + n + 
                            struct.pack('B', int(a)) + struct.pack('<f', float(w)))

            f_csv.write(csv_buffer)
            
    print(f"✅ Готово за {time.time() - start_time:.2f}с")