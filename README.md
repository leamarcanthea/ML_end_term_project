# Far-right vote by commune (2022 presidential election)

End-term project, M2 EDS. We study the far-right vote (Le Pen + Zemmour, first round 2022) in the 34,698 communes of mainland France that have votes, with two goals:

- **Explain**: is the closure of bars associated with a higher far-right vote?
- **Predict**: how well can we predict the vote, and what does each family of variables add?


## 1. Structure of the repository

```
ML_end_term_project/
│
├── README.md
├── pyproject.toml                          # Python packages (uv)
├── .gitignore                              # files that git must ignore (raw data)
│
├── data/
│   ├── raw_data/                           # original files, NOT on GitHub (too large)
│   └── clean_data/                         # files created by the scripts, on GitHub
│       ├── public_services/                # emergency care, maternity wards, high schools, doctors
│       └── final_dataset.parquet           # THE dataset for the models: one row per commune
│
└── src/
    └── ml_farright/
        ├── 0_COG_clean.py                  # official list of communes
        ├── 0_passage_table.py              # correspondence table: old commune code -> our code
        ├── 0_votes_2022_clean.py           # 2022 votes (what we want to explain)
        ├── 0_pastelec.py                   # past elections: 2002 and 2017
        ├── 0_SIREN_clean.py                # bars, bakeries, restaurants, associations
        ├── 0_school_closure.py             # nursery and primary schools
        ├── 0_BPE_geoloc_2021.py            # culture, sport, train stations
        ├── 0_public_services_clean.py      # emergency care, maternity wards, high schools, doctors
        ├── 0_2002income.py                 # income in 2002
        ├── 0_rurality_clean.py             # rural/urban, population in 2019
        ├── 0_construire_indicateurs_rp2018.py            # 2018 census
        ├── 0_construire_variations-demog_2013_2018.py    # census, change 2013-2018
        ├── 0_census_1999.py                # situation in 1999, before the closures
        │
        ├── 1_data_loading.py               # runs all the scripts above, in the right order
        ├── 2_merge.py                      # merges everything into final_dataset.parquet
        │
        └── additional_checks/              # checks, not needed to build the dataset
```

The number at the start of a script gives the order: `0_` cleans one source, `1_` runs all the `0_` scripts, `2_` merges the results.


## 2. Run the project


```bash
uv sync                                     # first time only: installs the packages

python src/ml_farright/1_data_loading.py    # cleans everything (long, needs the raw data)
python src/ml_farright/2_merge.py           # creates the final dataset
```


## 3. Working with git


### First time only: get the project

```bash
git clone https://github.com/leamarcanthea/ML_end_term_project.git
cd ML_end_term_project
```

### Step 1. Start from an up-to-date `main`

```bash
git switch main
git pull
```

### Step 2. Create your branch

```bash
git switch -c my-bloody-branch
```


### Step 3. Work, then save your changes

```bash
git status                                  #which files did I change?
git add src/ml_farright/my_script.py        #choose the files to save
git commit -m "Add the first regression"    # save them with a short message
```


### Step 4. Send your branch to GitHub

```bash
git push -u origin my-bloody-branch         # first push of the branch
git push                                    # the next times
```

### Step 5. Open a pull request

1. Go to the repository on GitHub and click on **Compare & pull request**.
2. Check that it goes **from your branch to `main`**.
3. Write in one or two sentences what you changed.
4. Click on **Create pull request**, and ask someone in the team to have a look.
5. When everyone agrees, click on **Merge pull request**, then on **Delete branch**.

### Step 6. After the merge

```bash
git switch main
git pull                                    # get the new version of main
git branch -d my-bloody-branch              # delete the old branch on your computer
```

For the next task, start again from step 1 with a **new** branch. Tell the others that `main` has changed.


## 4. Common problems

### There is a conflict

Two people changed the same lines. Git marks them in the file:

```
<<<<<<< HEAD
my version
=======
the version of main
>>>>>>> main
```

Keep the right version, delete the three lines with the symbols, then:

```bash
git add the_file.py
git commit
```

If you are not sure, `git merge --abort` cancels everything and brings you back to where you were before the merge.

### I started to work on `main` by mistake

If nothing is committed yet, create your branch now. Your changes follow you:

```bash
git switch -c my-branch
```

### I added a file by mistake, but I haven't committed yet

```bash
git restore --staged the_file.csv           # the file stays on your computer
```




